//! Encoder: float mapping, value grids and per-stream backend choice, given a predictor plan.
//! Plan discovery stays in Python (`src/tcz_discover.py`); a plan can be taken from any TCZ2 file.

use crate::backend::{delta, put_sv, put_uv, rice_encode, varints, CONST, PCODEC, RICE, ZSTD};
use crate::float::{ColType, Column, FLOAT_BITS, FLOAT_DEC, FLOAT_DEC_MASK, FLOAT_SCALED, HAS_CORR, HAS_MASK, INT};
use crate::predict::{decode_order, evaluate, features, floor_div, write_plan, Plan, Predictor, HYPOT, HYPOT_RATIO, LINEAR, PROD, PROD3};
use crate::{err, snap_residual, Result, CRC, FLOAT_VIEW, MAGIC};

const SAFE: i64 = 1 << 61;
const LIMIT: f64 = 4611686018427387904.0;
const SAMPLE: usize = 4096;
const RAW_PREFERENCE: f64 = 0.85;
const PIN_SLACK_BITS: f64 = 0.5;   // a template scale may cost this much per value before it is replaced
const DIVISORS: [u64; 15] = [1, 2, 3, 4, 6, 7, 8, 9, 12, 16, 24, 32, 36, 60, 64];
const SPECIAL: [(u64, i64); 5] = [
    (0x7FF8000000000000, 1),
    (0x7FF0000000000000, 2),
    (0xFFF0000000000000, 3),
    (0x8000000000000000, 4),
    (0xFFF8000000000000, 5),
];

/// In `Options::allow`: Zstd above level 3 runs only on the delta order Zstd-3 packs best (not stored in the file).
pub const GATED: u8 = 9;

pub struct Options {
    pub block_rows: usize,
    pub level: i32,
    pub allow: Vec<u8>,
    pub use_grid: bool,
    pub checksum: bool,
    pub learn_rows: usize,
    /// Blocks are encoded on this many threads; the file is the same for any count.
    pub threads: usize,
}

impl Default for Options {
    fn default() -> Self {
        Options { block_rows: 4096, level: 19, allow: vec![ZSTD, RICE, PCODEC], use_grid: true, checksum: false, learn_rows: 2048, threads: 1 }
    }
}

fn pco_len<T: pco::data_types::Number>(v: &[T]) -> usize {
    pco::standalone::simple_compress(v, &pco::ChunkConfig::default()).map(|b| b.len()).unwrap_or(usize::MAX)
}

fn cost(values: &[i64]) -> f64 {
    let bits = |it: &mut dyn Iterator<Item = i64>, n: usize| -> f64 {
        let s: f64 = it.map(|d| {
            let d = d as f64;
            let z = if d >= 0.0 { 2.0 * d } else { -2.0 * d - 1.0 };
            (1.0 + z).log2()
        }).sum();
        s / n as f64
    };
    let mut best = f64::INFINITY;
    if !values.is_empty() {
        best = best.min(bits(&mut values.iter().copied(), values.len()));
    }
    if values.len() > 1 {
        best = best.min(bits(&mut values.windows(2).map(|w| w[1].wrapping_sub(w[0])), values.len() - 1));
    }
    best
}

fn scale(e: u8, d: u64) -> f64 {
    ColType { kind: FLOAT_SCALED, exp: e, div: d, flags: 0 }.scale()
}

fn split(vals: &[f64], m: f64) -> (Vec<i64>, Vec<i64>) {
    vals.iter()
        .map(|&v| {
            // Base the bit correction on the stored integer, not a transient -0.0.
            let k = (v * m).round_ties_even() as i64;
            (k, (v.to_bits() as i64).wrapping_sub((k as f64 / m).to_bits() as i64))
        })
        .unzip()
}

fn choose_scale(vals: &[f64]) -> Option<(u8, u64)> {
    if vals.is_empty() {
        return Some((0, 1));
    }
    let big = vals.iter().fold(0f64, |a, &v| a.max(v.abs()));
    let step = (vals.len() / SAMPLE).max(1);
    let sample: Vec<f64> = vals.iter().step_by(step).take(SAMPLE).copied().collect();
    let mut best: Option<(f64, u8, u64)> = None;
    for e in 0..16u8 {
        for &d in &DIVISORS {
            if big * scale(e, d) >= 4503599627370496.0 {
                continue;
            }
            let (k, corr) = split(&sample, scale(e, d));
            let score = cost(&k) + cost(&corr);
            if best.is_none_or(|b| score < b.0 - 1e-9) {
                best = Some((score, e, d));
            }
            if d == 1 && corr.iter().all(|&c| c == 0) {
                return Some((e, 1));
            }
        }
    }
    best.map(|b| (b.1, b.2))
}

type Mapped = (ColType, Vec<i64>, Vec<Vec<i64>>);

fn plain(kind: u8, ints: Vec<i64>) -> Mapped {
    (ColType { kind, exp: 0, div: 1, flags: 0 }, ints, vec![])
}

/// One column as int64 channels: (type, main channel, extra channels).
/// With `pin`, a float column keeps the template's scale so a plan learned on it stays valid.
pub fn to_ints(col: &Column, pin: Option<&ColType>) -> Mapped {
    let col = match col {
        Column::Int(v) => return plain(INT, v.clone()),
        Column::Float(v) => v,
    };
    let raw = || plain(FLOAT_BITS, col.iter().map(|x| x.to_bits() as i64).collect());
    let code: Vec<i64> = col.iter().map(|x| SPECIAL.iter().find(|s| s.0 == x.to_bits()).map_or(0, |s| s.1)).collect();
    if col.iter().zip(&code).any(|(x, &c)| x.is_nan() && c == 0) {
        return raw();
    }
    let vals: Vec<f64> = col.iter().zip(&code).filter(|(_, &c)| c == 0).map(|(&x, _)| x).collect();
    if let Some(t) = pin.filter(|t| matches!(t.kind, FLOAT_DEC | FLOAT_DEC_MASK | FLOAT_SCALED)) {
        let big = vals.iter().fold(0f64, |a, &v| a.max(v.abs()));
        if big * t.scale() >= 4503599627370496.0 {
            return raw();
        }
        let (k, corr) = split(&vals, t.scale());
        if corr.iter().all(|&c| c == 0) {
            return build(col.len(), code, t.exp, t.div, k, corr);
        }
        if let Some((e, d)) = choose_scale(&vals) {
            let sample = |v: &[i64]| v.iter().step_by((v.len() / SAMPLE).max(1)).take(SAMPLE).copied().collect::<Vec<_>>();
            let (k2, corr2) = split(&vals, scale(e, d));
            let pinned = cost(&sample(&k)) + cost(&sample(&corr));
            let free = cost(&sample(&k2)) + cost(&sample(&corr2));
            if pinned > free + PIN_SLACK_BITS {
                return build(col.len(), code, e, d, k2, corr2);
            }
        }
        return build(col.len(), code, t.exp, t.div, k, corr);
    }
    if pin.is_some_and(|t| t.kind == FLOAT_BITS) {
        return raw();
    }
    let Some((e, d)) = choose_scale(&vals) else { return raw() };
    let (k, corr) = split(&vals, scale(e, d));
    if !vals.is_empty() && corr.iter().any(|&c| c != 0) {
        let h = vals.len().min(SAMPLE);
        let scaled = pco_len(&k[..h]).saturating_add(pco_len(&corr[..h]));
        if (pco_len(&vals[..h]) as f64) < RAW_PREFERENCE * scaled as f64 {
            return raw();
        }
    }
    build(col.len(), code, e, d, k, corr)
}

fn build(n: usize, code: Vec<i64>, e: u8, d: u64, k: Vec<i64>, corr: Vec<i64>) -> Mapped {
    let has_corr = corr.iter().any(|&c| c != 0);
    let has_mask = code.iter().any(|&c| c != 0);
    let mut full_k = vec![0i64; n];
    let mut full_corr = vec![0i64; n];
    let mut j = 0;
    let mut last = k.first().copied().unwrap_or(0);
    for i in 0..n {
        if code[i] == 0 {
            last = k[j];
            full_corr[i] = corr[j];
            j += 1;
        }
        full_k[i] = last;
    }
    let mut extras = vec![];
    if has_mask {
        extras.push(code);
    }
    if has_corr {
        extras.push(full_corr);
    }
    let t = if d == 1 && !has_corr {
        ColType { kind: if has_mask { FLOAT_DEC_MASK } else { FLOAT_DEC }, exp: e, div: 1, flags: 0 }
    } else {
        ColType { kind: FLOAT_SCALED, exp: e, div: d, flags: has_mask as u8 * HAS_MASK | has_corr as u8 * HAS_CORR }
    };
    (t, full_k, extras)
}

/// Role of every internal channel: (column, 0 value / 1 exception mask / 2 ulp correction).
fn roles(types: &[ColType]) -> Vec<(usize, u8)> {
    let mut r: Vec<(usize, u8)> = (0..types.len()).map(|i| (i, 0)).collect();
    for (i, t) in types.iter().enumerate() {
        if t.kind == FLOAT_DEC_MASK || t.kind == FLOAT_SCALED && t.flags & HAS_MASK != 0 {
            r.push((i, 1));
        }
        if t.kind == FLOAT_SCALED && t.flags & HAS_CORR != 0 {
            r.push((i, 2));
        }
    }
    r
}

/// Plan re-indexed from the template's channel layout to this data's; predictors whose channels
/// no longer exist are dropped, and so are those on columns whose scale changed.
fn remap(plan: &Plan, from: &[ColType], to: &[ColType]) -> Plan {
    let (src, dst) = (roles(from), roles(to));
    let index = |ch: usize| -> Option<usize> {
        let role = *src.get(ch)?;
        let (a, b) = (from.get(role.0)?, to.get(role.0)?);
        let class = |t: &ColType| (t.kind == INT, t.kind == FLOAT_BITS);
        if (a.exp, a.div) != (b.exp, b.div) && role.1 != 1 || class(a) != class(b) {
            return None;
        }
        dst.iter().position(|&r| r == role)
    };
    let mut out: Plan = vec![None; dst.len()];
    for (t, q) in plan.iter().enumerate() {
        let Some(q) = q else { continue };
        let (Some(nt), Some(ns)) = (index(t), q.sources.iter().map(|&s| index(s)).collect::<Option<Vec<_>>>()) else { continue };
        out[nt] = Some(Predictor { sources: ns, ..q.clone() });
    }
    out
}

pub fn grid(col: &[i64]) -> (i64, i64) {
    if col.is_empty() || col.iter().any(|&v| v >= SAFE || v <= -SAFE) {
        return (0, 1);
    }
    let first = col[0];
    let mut g = 0u64;
    for &v in col {
        g = gcd(g, (v - first).unsigned_abs());
    }
    let step = if g == 0 { 1 } else { g as i64 };
    (first.rem_euclid(step), step)
}

fn gcd(mut a: u64, mut b: u64) -> u64 {
    while b != 0 {
        (a, b) = (b, a % b);
    }
    a
}

fn max_abs(v: &[i64]) -> f64 {
    v.iter().map(|x| x.unsigned_abs()).max().unwrap_or(0) as f64
}

fn fits(p: &Predictor, src: &[&[i64]]) -> bool {
    let big: Vec<f64> = src.iter().map(|c| max_abs(c)).collect();
    if big.iter().any(|&b| b >= (1u64 << 40) as f64) {
        return false;
    }
    let up = 2f64.powi((-p.shift).max(0) as i32);
    let down = 2f64.powi(p.shift.max(0) as i32);
    if p.kind == LINEAR {
        let mag: f64 = p.weights.iter().zip(&big).map(|(&w, &b)| w.unsigned_abs() as f64 * b).sum();
        return mag * up * 2.0 < LIMIT;
    }
    let unsafe_in = match p.kind {
        PROD | HYPOT | HYPOT_RATIO => big[0].max(big[1]).powi(2) * 2.0 >= LIMIT,
        PROD3 => big[0] * big[1] * big[2] * 2.0 >= LIMIT,
        _ => false,
    };
    if unsafe_in {
        return false;
    }
    let n = src[0].len();
    let (mut num, mut den) = (0u64, 1u64);
    for i in 0..n {
        let (a, b) = features(p.kind, src, i);
        num = num.max(a.unsigned_abs());
        den = den.max(b.unsigned_abs());
    }
    num as f64 * p.weights[0].unsigned_abs() as f64 * up * 2.0 < LIMIT && den as f64 * down * 2.0 < LIMIT
}

struct Streams {
    zstd: zstd::bulk::Compressor<'static>,
    fast: zstd::bulk::Compressor<'static>,
    level: i32,
}

impl Streams {
    fn compress(&mut self, values: &[i64], allow: &[u8]) -> Result<(u8, u8, Vec<u8>)> {
        if values.iter().all(|&v| v == 0) {
            return Ok((CONST, 0, vec![]));
        }
        let mut best: Option<(u8, u8, Vec<u8>)> = None;
        let mut offer = |b: (u8, u8, Vec<u8>)| {
            if best.as_ref().is_none_or(|x| b.2.len() < x.2.len()) {
                best = Some(b);
            }
        };
        let mut pick = None;
        if allow.contains(&GATED) && allow.contains(&ZSTD) && self.level > 3 {
            let mut sizes = [0usize; 3];
            for order in 0..3u8 {
                sizes[order as usize] = self.fast.compress(&varints(&delta(values, order))).map_err(|e| err(&format!("zstd: {e}")))?.len();
            }
            pick = (0..3u8).min_by_key(|&o| (sizes[o as usize], o));
        }
        for order in 0..3u8 {
            let d = delta(values, order);
            if allow.contains(&ZSTD) && pick.is_none_or(|p| p == order) {
                let z = self.zstd.compress(&varints(&d)).map_err(|e| err(&format!("zstd: {e}")))?;
                offer((ZSTD, order, z));
            }
            if allow.contains(&RICE) {
                offer((RICE, order, rice_encode(&d)));
            }
        }
        if allow.contains(&PCODEC) {
            let p = pco::standalone::simple_compress(values, &pco::ChunkConfig::default()).map_err(|e| err(&format!("pcodec: {e}")))?;
            offer((PCODEC, 0, p));
        }
        best.ok_or_else(|| err("no usable backend"))
    }
}

fn float_view(col: &[i64]) -> Option<Vec<u8>> {
    let f: Vec<f64> = col.iter().map(|&b| f64::from_bits(b as u64)).collect();
    let payload = pco::standalone::simple_compress(&f, &pco::ChunkConfig::default()).ok()?;
    let back: Vec<f64> = pco::standalone::simple_decompress(&payload).ok()?;
    (back.iter().map(|x| x.to_bits() as i64).eq(col.iter().copied())).then_some(payload)
}

fn encode_block(data: &[&[i64]], plan: &Plan, order: &[usize], grids: &[(i64, i64)], o: &Options, raw_float: &[bool], s: &mut Streams) -> Result<Vec<u8>> {
    let rows = data.first().map_or(0, |c| c.len());
    let mut out = Vec::new();
    put_uv(&mut out, rows as u64);
    for &c in order {
        let col = data[c];
        let (mut base, mut step) = if o.use_grid { grid(col) } else { (0, 1) };
        if o.use_grid && !col.is_empty() && col[0].unsigned_abs() < SAFE as u64 && col.iter().all(|&v| v == col[0]) {
            (base, step) = if grids[c].0 == col[0] { grids[c] } else { (col[0], 1) };
        }
        let default = (base, step) == grids[c];
        let mut options = vec![(0u8, col.iter().map(|&v| floor_div(v.wrapping_sub(base), step)).collect::<Vec<_>>())];
        if let Some(p) = &plan[c] {
            let src: Vec<&[i64]> = p.sources.iter().map(|&s| data[s]).collect();
            if fits(p, &src) && max_abs(col) < SAFE as f64 {
                let mut pred = vec![0i64; rows];
                evaluate(p, &src, &mut pred);
                if max_abs(&pred) < SAFE as f64 {
                    options.push((1, snap_residual(col, &pred, base, step)));
                }
            }
        }
        let mut best: Option<Vec<u8>> = None;
        for (used, stream) in options {
            let (backend, ord, payload) = s.compress(&stream, &o.allow)?;
            let mut chunk = vec![used << 7 | (default as u8) << 6 | backend << 4 | ord];
            if !default {
                put_sv(&mut chunk, base);
                put_uv(&mut chunk, step as u64);
            }
            put_uv(&mut chunk, payload.len() as u64);
            chunk.extend_from_slice(&payload);
            if best.as_ref().is_none_or(|b| chunk.len() < b.len()) {
                best = Some(chunk);
            }
        }
        let mut best = best.unwrap();
        if raw_float[c] && o.allow.contains(&PCODEC) {
            if let Some(view) = float_view(col) {
                let plain = grids[c] == (0, 1);
                let mut chunk = vec![(plain as u8) << 6 | PCODEC << 4 | FLOAT_VIEW];
                if !plain {
                    put_sv(&mut chunk, 0);
                    put_uv(&mut chunk, 1);
                }
                put_uv(&mut chunk, view.len() as u64);
                chunk.extend_from_slice(&view);
                if chunk.len() < best.len() {
                    best = chunk;
                }
            }
        }
        out.extend_from_slice(&best);
    }
    Ok(out)
}

/// Encode columns with a plan learned elsewhere, given with the column types it was learned for.
/// If those types differ from this data's, predictors that touch extra channels are dropped.
/// Returns the file and how many template predictors could not be used (a sign the plan should be relearned).
pub fn encode(columns: &[Column], plan: Option<(&Plan, &[ColType])>, o: &Options) -> Result<(Vec<u8>, usize)> {
    if o.block_rows < 1 {
        return Err(err("block_rows must be positive"));
    }
    let rows = columns.first().map_or(0, |c| c.len());
    if columns.iter().any(|c| c.len() != rows) {
        return Err(err("columns differ in length"));
    }
    let template = plan.map(|(_, t)| t).filter(|t| t.len() == columns.len());
    let pins: Vec<Option<&ColType>> = (0..columns.len()).map(|i| template.and_then(|t| t.get(i))).collect();
    let maps: Vec<_> = columns.iter().zip(&pins).map(|(c, pin)| to_ints(c, *pin)).collect();
    let ncols = maps.len();
    let mut data: Vec<Vec<i64>> = maps.iter().map(|m| m.1.clone()).collect();
    data.extend(maps.iter().flat_map(|m| m.2.iter().cloned()));
    let nint = data.len();
    let mut p: Plan = vec![None; nint];
    let mut dropped = plan.map_or(0, |(g, _)| g.iter().flatten().count());
    if let Some((given, types)) = plan {
        if types.len() == ncols && given.len() == roles(types).len() {
            let mine: Vec<ColType> = maps.iter().map(|m| m.0).collect();
            p = remap(given, types, &mine);
            dropped = given.iter().flatten().count() - p.iter().flatten().count();
        }
    }
    let learn = rows.min(o.block_rows.max(o.learn_rows));
    let grids: Vec<(i64, i64)> = data.iter().map(|c| if o.use_grid && rows > 0 { grid(&c[..learn]) } else { (0, 1) }).collect();
    let raw_float: Vec<bool> = (0..nint).map(|i| i < ncols && maps[i].0.kind == FLOAT_BITS).collect();
    let mut out = MAGIC.to_vec();
    for v in [rows as u64, o.block_rows as u64, ncols as u64, if o.checksum { CRC } else { 0 }] {
        put_uv(&mut out, v);
    }
    for (t, _, _) in &maps {
        out.extend_from_slice(&[t.kind, t.exp]);
        if t.kind == FLOAT_SCALED {
            put_uv(&mut out, t.div);
            out.push(t.flags);
        }
    }
    write_plan(&mut out, &p);
    for &(base, step) in &grids {
        put_sv(&mut out, base);
        put_uv(&mut out, step as u64);
    }
    if o.checksum {
        out.extend_from_slice(&crc32fast::hash(&out).to_le_bytes());
    }
    let order = decode_order(&p);
    let starts: Vec<usize> = (0..rows).step_by(o.block_rows).collect();
    let run = |range: &[usize]| -> Result<Vec<Vec<u8>>> {
        let mut zstd = zstd::bulk::Compressor::new(o.level).map_err(|e| err(&format!("zstd: {e}")))?;
        zstd.include_checksum(false).map_err(|e| err(&format!("zstd: {e}")))?;
        zstd.include_contentsize(true).map_err(|e| err(&format!("zstd: {e}")))?;
        let mut fast = zstd::bulk::Compressor::new(3).map_err(|e| err(&format!("zstd: {e}")))?;
        fast.include_checksum(false).map_err(|e| err(&format!("zstd: {e}")))?;
        fast.include_contentsize(true).map_err(|e| err(&format!("zstd: {e}")))?;
        let mut s = Streams { zstd, fast, level: o.level };
        range.iter().map(|&start| {
            let end = (start + o.block_rows).min(rows);
            let block: Vec<&[i64]> = data.iter().map(|c| &c[start..end]).collect();
            encode_block(&block, &p, &order, &grids, o, &raw_float, &mut s)
        }).collect()
    };
    let threads = o.threads.clamp(1, starts.len().max(1));
    let blocks: Vec<Vec<u8>> = if threads == 1 {
        run(&starts)?
    } else {
        let per = starts.len().div_ceil(threads);
        std::thread::scope(|sc| {
            let handles: Vec<_> = starts.chunks(per).map(|r| sc.spawn(move || run(r))).collect();
            handles.into_iter().map(|h| h.join().map_err(|_| err("encoder thread panicked"))?).collect::<Result<Vec<_>>>()
        })?.into_iter().flatten().collect()
    };
    for b in blocks {
        put_uv(&mut out, b.len() as u64);
        out.extend_from_slice(&b);
        if o.checksum {
            out.extend_from_slice(&crc32fast::hash(&b).to_le_bytes());
        }
    }
    Ok((out, dropped))
}
