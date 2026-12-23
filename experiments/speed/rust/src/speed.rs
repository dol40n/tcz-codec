//! Fast encoder modes for TCZ2 (direct, mix38, mix32).

use crate::backend::{put_sv, put_uv, PCODEC};
use crate::counters::*;
use crate::encode::{encode_record, float_view, grid, new_streams, to_ints, Options};
use crate::float::{from_ints, ColType, Column, FLOAT_BITS, FLOAT_SCALED, HAS_CORR, HAS_MASK, INT};
use crate::predict::{write_plan, Plan};
use crate::streams::{with_menu, BACKEND3_K, BACKEND3_R};
use crate::{err, Result, FLOAT_VIEW, MAGIC};
use std::time::Instant;

#[derive(Clone, Copy, PartialEq)]
pub enum Mode {
    Direct,
    Mix { refine_blocks: usize },
}

pub struct Decision {
    pub column: usize,
    pub mapped: ColType,
    pub candidate: bool,
    pub probe: Option<[usize; 3]>,
    pub zero_r: bool,
    pub refine: Option<[usize; 3]>,
    pub pair: bool,
    pub reason: &'static str,
}

pub struct Clock {
    last: (f64, f64, Instant),
    pub marks: Vec<(&'static str, f64, f64, f64)>,
}

impl Clock {
    pub fn start() -> Self {
        let (u, s, _) = rusage();
        Clock { last: (u, s, Instant::now()), marks: vec![] }
    }

    fn mark(&mut self, name: &'static str) {
        let (u, s, _) = rusage();
        let now = Instant::now();
        self.marks.push((name, u - self.last.0, s - self.last.1, (now - self.last.2).as_secs_f64()));
        self.last = (u, s, now);
    }
}

fn plen<T: pco::data_types::Number>(v: &[T]) -> Result<usize> {
    pco::standalone::simple_compress(v, &pco::ChunkConfig::default()).map(|b| b.len()).map_err(|e| err(&format!("pcodec: {e}")))
}

fn bits(v: &[f64]) -> Vec<i64> {
    v.iter().map(|x| x.to_bits() as i64).collect()
}

const DIRECT_BITS: ColType = ColType { kind: FLOAT_BITS, exp: 0, div: 1, flags: 0 };

struct Col {
    t: ColType,
    main: Vec<i64>,
    corr: Option<Vec<i64>>,
}

fn keeps(l: [usize; 3]) -> bool {
    20 * l[0] as u128 >= 17 * (l[1] as u128 + l[2] as u128)
}

fn direct_time(col: &[i64]) -> Option<Vec<u8>> {
    bump(TIME_PCO);
    let payload = pco::standalone::simple_compress(col, &pco::ChunkConfig::default()).ok()?;
    bump(TIME_CHECK);
    let back: Vec<i64> = pco::standalone::simple_decompress(&payload).ok()?;
    (back == col).then_some(payload)
}

fn chunk(flags: u8, payload: &[u8]) -> Vec<u8> {
    let mut c = vec![flags];
    put_uv(&mut c, payload.len() as u64);
    c.extend_from_slice(payload);
    c
}

pub fn encode(columns: &[Column], mode: Mode, backend3: bool, o: &Options, clock: &mut Clock) -> Result<(Vec<u8>, Vec<Decision>)> {
    let (rows, br) = (columns.first().map_or(0, |c| c.len()), o.block_rows);
    if br < 1 || columns.iter().any(|c| c.len() != rows) || o.checksum || o.threads != 1 {
        return Err(err("the fast modes need equal columns, block_rows >= 1, one thread and no checksum"));
    }
    if backend3 && mode == Mode::Direct {
        return Err(err("BACKEND-3 applies to the Mix modes only"));
    }
    let (o_k, o_r) = (with_menu(o, BACKEND3_K), with_menu(o, BACKEND3_R));
    let mut cols: Vec<Col> = Vec::with_capacity(columns.len());
    let mut dec: Vec<Decision> = Vec::with_capacity(columns.len());
    for (i, col) in columns.iter().enumerate() {
        let (c, d) = match (col, mode) {
            (Column::Int(v), _) => {
                let t = ColType { kind: INT, exp: 0, div: 1, flags: 0 };
                (Col { t, main: v.clone(), corr: None }, (t, false, "int64 direct"))
            }
            (Column::Float(v), Mode::Direct) => (Col { t: DIRECT_BITS, main: bits(v), corr: None }, (DIRECT_BITS, false, "direct mode")),
            (Column::Float(v), Mode::Mix { .. }) => {
                let (t, k, mut ex) = to_ints(col, None);
                if t.kind == FLOAT_SCALED && t.flags & HAS_CORR != 0 && t.flags & HAS_MASK == 0 && ex.len() == 1 {
                    (Col { t, main: k, corr: ex.pop() }, (t, true, "candidate"))
                } else if t.kind == FLOAT_BITS {
                    (Col { t: DIRECT_BITS, main: k, corr: None }, (t, false, "mapped to raw bits"))
                } else {
                    (Col { t: DIRECT_BITS, main: bits(v), corr: None }, (t, false, "not scaled with correction only"))
                }
            }
        };
        dec.push(Decision { column: i, mapped: d.0, candidate: d.1, probe: None, zero_r: false, refine: None, pair: d.1, reason: d.2 });
        cols.push(c);
    }
    clock.mark("prep_mapping_a0");

    if let Mode::Mix { refine_blocks } = mode {
        if rows < br.max(refine_blocks * br) {
            return Err(err("not enough full blocks for the probes"));
        }
        for (i, c) in cols.iter_mut().enumerate() {
            let Some(r) = &c.corr else { continue };
            let Column::Float(x) = &columns[i] else { continue };
            let probe = |b: usize, ctr: usize| -> Result<[usize; 3]> {
                let s = b * br..(b + 1) * br;
                for _ in 0..3 {
                    bump(ctr);
                }
                Ok([plen(&x[s.clone()])?, plen(&c.main[s.clone()])?, plen(&r[s])?])
            };
            let first = probe(0, PROBE_B)?;
            let d = &mut dec[i];
            d.probe = Some(first);
            d.zero_r = r[..br].iter().all(|&v| v == 0);
            d.pair = keeps(first);
            d.reason = if d.pair { "first block keeps pair" } else { "first block direct" };
            if d.pair && d.zero_r && refine_blocks > 0 {
                let mut sum = first;
                for b in 1..refine_blocks {
                    let l = probe(b, PROBE_REFINE)?;
                    (0..3).for_each(|j| sum[j] += l[j]);
                }
                d.refine = Some(sum);
                d.pair = keeps(sum);
                d.reason = if d.pair { "refinement keeps pair" } else { "refinement direct" };
            }
            if !d.pair {
                *c = Col { t: DIRECT_BITS, main: bits(x), corr: None };
            }
        }
    }
    clock.mark("probes_b_refine");

    for (i, c) in cols.iter_mut().enumerate() {
        let Some(r) = &c.corr else { continue };
        let Column::Float(x) = &columns[i] else { continue };
        bump(PAIR_CHECK);
        let ok = matches!(from_ints(&c.t, c.main.clone(), &[r.as_slice()])?, Column::Float(b) if b.iter().map(|f| f.to_bits()).eq(x.iter().map(|f| f.to_bits())));
        if !ok {
            bump(PAIR_FALLBACK);
            dec[i].pair = false;
            dec[i].reason = "pair reconstruction failed, written direct";
            *c = Col { t: DIRECT_BITS, main: bits(x), corr: None };
        }
    }
    clock.mark("pair_checks");

    let ncols = cols.len();
    let types: Vec<ColType> = cols.iter().map(|c| c.t).collect();
    let mut data: Vec<Vec<i64>> = Vec::with_capacity(ncols * 2);
    let mut extras = vec![];
    for c in cols {
        data.push(c.main);
        if let Some(r) = c.corr {
            extras.push(r);
        }
    }
    data.extend(extras);
    let nint = data.len();
    let learn = rows.min(br.max(o.learn_rows));
    let grids: Vec<(i64, i64)> = (0..nint)
        .map(|i| if i < ncols && types[i].kind != FLOAT_SCALED || !o.use_grid || rows == 0 { (0, 1) } else { grid(&data[i][..learn]) })
        .collect();
    let plan: Plan = vec![None; nint];
    let mut out = MAGIC.to_vec();
    for v in [rows as u64, br as u64, ncols as u64, 0] {
        put_uv(&mut out, v);
    }
    for t in &types {
        out.extend_from_slice(&[t.kind, t.exp]);
        if t.kind == FLOAT_SCALED {
            put_uv(&mut out, t.div);
            out.push(t.flags);
        }
    }
    write_plan(&mut out, &plan);
    for &(base, step) in &grids {
        put_sv(&mut out, base);
        put_uv(&mut out, step as u64);
    }
    let raw_float = vec![false; nint];
    let mut s = new_streams(o)?;
    clock.mark("header_grids_buffers");

    let mut blocks = Vec::with_capacity(rows.div_ceil(br));
    for start in (0..rows).step_by(br) {
        let end = (start + br).min(rows);
        let block: Vec<&[i64]> = data.iter().map(|c| &c[start..end]).collect();
        let mut body = Vec::new();
        put_uv(&mut body, (end - start) as u64);
        for ch in 0..nint {
            let direct = ch < ncols && types[ch].kind != FLOAT_SCALED;
            let rec = if direct && types[ch].kind == INT {
                direct_time(block[ch]).map(|p| chunk(1 << 6 | PCODEC << 4, &p)).ok_or(TIME_FALLBACK)
            } else if direct {
                float_view(block[ch]).map(|p| chunk(1 << 6 | PCODEC << 4 | FLOAT_VIEW, &p)).ok_or(VIEW_FALLBACK)
            } else {
                Err(STOCK_RECORD)
            };
            let rec = match rec {
                Ok(r) => r,
                Err(why) => {
                    bump(why);
                    if why != STOCK_RECORD {
                        bump(STOCK_RECORD);
                    }
                    let oc = if !backend3 || direct { o } else if ch < ncols { &o_k } else { &o_r };
                    encode_record(&block, ch, &plan, &grids, oc, &raw_float, &mut s)?
                }
            };
            body.extend_from_slice(&rec);
        }
        blocks.push(body);
    }
    clock.mark("block_packing");

    for b in blocks {
        put_uv(&mut out, b.len() as u64);
        out.extend_from_slice(&b);
    }
    clock.mark("final_assembly");
    Ok((out, dec))
}

pub fn decisions_json(dec: &[Decision]) -> String {
    let arr = |a: Option<[usize; 3]>| a.map_or("null".to_string(), |v| format!("[{}, {}, {}]", v[0], v[1], v[2]));
    let rows: Vec<String> = dec
        .iter()
        .map(|d| {
            format!(
                "{{\"column\": {}, \"mapped\": [{}, {}, {}, {}], \"candidate\": {}, \"probe_xkr\": {}, \"zero_r_first_block\": {}, \"refine_xkr\": {}, \"pair\": {}, \"reason\": \"{}\"}}",
                d.column, d.mapped.kind, d.mapped.exp, d.mapped.div, d.mapped.flags, d.candidate, arr(d.probe), d.zero_r, arr(d.refine), d.pair, d.reason
            )
        })
        .collect();
    format!("[\n{}\n]", rows.join(",\n"))
}
