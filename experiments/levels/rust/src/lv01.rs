//! LV01 research file reader and writer.

use crate::ceiling::{learn_on, special, BR, PREFIX, RANKS, TIME_FLAGS, TRAIN, VIEW_FLAGS};
use crate::io::Col;
use crate::model::Model;
use crate::repr::{self, get_uv, put_uv, Dict};
use pco::standalone::{simple_compress, simple_decompress};
use pco::ChunkConfig;
use std::collections::HashMap;

pub const DESC_CAP: usize = 4096;
const VALIDATION: (usize, usize) = (TRAIN, PREFIX);

#[derive(Clone, Copy, PartialEq)]
pub enum Mode {
    Direct,
    Rule,
    RuleNoF,
    Hindsight,
}

fn d_record(c: &Col, s: usize, e: usize) -> Vec<u8> {
    let (flag, p) = match c {
        Col::Int(v) => (TIME_FLAGS, simple_compress(&v[s..e], &ChunkConfig::default()).unwrap()),
        Col::Float(v) => (VIEW_FLAGS, repr::pco_f64(&v[s..e])),
    };
    let mut r = vec![flag];
    put_uv(&mut r, p.len() as u64);
    r.extend(p);
    r
}

enum Plan {
    Direct,
    Formula(Model),
    Dict(Dict),
}

fn record(plan: &Plan, x: &[f64]) -> Option<Vec<u8>> {
    let (r, e) = match plan {
        Plan::Direct => return None,
        Plan::Formula(m) => repr::formula(*m, x, 0),
        Plan::Dict(d) => repr::dict(d, x, 0),
    };
    (e <= x.len() / 32).then_some(r)
}

fn desc(plan: &Plan) -> Vec<u8> {
    match plan {
        Plan::Direct => vec![],
        Plan::Formula(m) => repr::model_desc(*m),
        Plan::Dict(d) => d.desc(),
    }
}

fn clean_blocks(x: &[f64], lo: usize, hi: usize) -> Vec<(usize, usize)> {
    (lo..hi.min(x.len())).step_by(BR).map(|s| (s, (s + BR).min(x.len()))).filter(|&(s, e)| !x[s..e].iter().any(|&v| special(v))).collect()
}

fn cost(plan: &Plan, x: &[f64], blocks: &[(usize, usize)], dlen: &mut dyn FnMut(usize, usize) -> usize) -> usize {
    let d = desc(plan).len();
    let head = if matches!(plan, Plan::Direct) { 0 } else { repr::uv_len(d as u64) + d };
    head + blocks.iter().map(|&(s, e)| record(plan, &x[s..e]).map_or_else(|| dlen(s, e), |r| r.len())).sum::<usize>()
}

fn dict_of(vals: &[f64], r: u32) -> Dict {
    let mut f: HashMap<u64, u32> = HashMap::new();
    vals.iter().for_each(|v| *f.entry(v.to_bits()).or_default() += 1);
    Dict::new(f.into_iter().filter(|e| e.1 >= r).map(|e| f64::from_bits(e.0)).collect())
}

fn plan_column(c: &Col, mode: Mode) -> Plan {
    let x = match (c, mode) {
        (Col::Float(x), m) if m != Mode::Direct && x.len() > PREFIX => x,
        _ => return Plan::Direct,
    };
    let col = Col::Float(x.clone());
    let mut dlen = |s: usize, e: usize| d_record(&col, s, e).len();
    let ranks = [1, RANKS[0], RANKS[1], RANKS[2]];
    let f = learn_on(&x[..TRAIN]);
    if mode == Mode::Hindsight {
        let test = clean_blocks(x, PREFIX, x.len());
        let vals: Vec<f64> = test.iter().flat_map(|&(s, e)| x[s..e].iter().copied()).collect();
        let mut best = (cost(&Plan::Direct, x, &test, &mut dlen), Plan::Direct);
        let mut cands: Vec<Plan> = ranks.iter().map(|&r| Plan::Dict(dict_of(&vals, r))).collect();
        cands.extend(f.map(Plan::Formula));
        for p in cands {
            let c = cost(&p, x, &test, &mut dlen);
            if c < best.0 {
                best = (c, p);
            }
        }
        return best.1;
    }
    let val = clean_blocks(x, VALIDATION.0, VALIDATION.1);
    let d_val = cost(&Plan::Direct, x, &val, &mut dlen);
    if mode == Mode::Rule {
        if let Some(m) = f {
            if 10 * cost(&Plan::Formula(m), x, &val, &mut dlen) <= 9 * d_val {
                return Plan::Formula(m);
            }
        }
    }
    let vv: Vec<f64> = val.iter().flat_map(|&(s, e)| x[s..e].iter().copied()).collect();
    if vv.is_empty() || 8 * dict_of(&vv, 1).vals.len() > 7 * vv.len() {
        return Plan::Direct;
    }
    let mut pick: Option<(usize, u32)> = None;
    for &r in &ranks {
        let p = Plan::Dict(dict_of(&vv, r));
        let c = cost(&p, x, &val, &mut dlen);
        if desc(&p).len() <= DESC_CAP && 10 * c <= 9 * d_val && pick.map_or(true, |b| c < b.0) {
            pick = Some((c, r));
        }
    }
    let Some((_, r)) = pick else { return Plan::Direct };
    let test = clean_blocks(x, PREFIX, x.len());
    let vals: Vec<f64> = test.iter().flat_map(|&(s, e)| x[s..e].iter().copied()).collect();
    let d = dict_of(&vals, r);
    if d.desc().len() > DESC_CAP {
        return Plan::Direct;
    }
    Plan::Dict(d)
}

pub struct Written {
    pub bytes: Vec<u8>,
    pub modes: Vec<u8>,
    pub header: usize,
}

pub fn write(cols: &[Col], mode: Mode) -> Written {
    let rows = cols[0].len();
    let plans: Vec<Plan> = cols.iter().map(|c| plan_column(c, mode)).collect();
    let mut out = b"LV01".to_vec();
    out.extend((cols.len() as u32).to_le_bytes());
    out.extend((rows as u64).to_le_bytes());
    out.extend((BR as u32).to_le_bytes());
    let mut modes = Vec::new();
    for (c, p) in cols.iter().zip(&plans) {
        let m = match p { Plan::Direct => 0, Plan::Formula(_) => 1, Plan::Dict(_) => 2 };
        out.extend([matches!(c, Col::Float(_)) as u8, m]);
        if m != 0 {
            let d = desc(p);
            put_uv(&mut out, d.len() as u64);
            out.extend(d);
        }
        modes.push(m);
    }
    let header = out.len();
    for s in (0..rows).step_by(BR) {
        let e = (s + BR).min(rows);
        let mut body = Vec::new();
        put_uv(&mut body, (e - s) as u64);
        for (c, p) in cols.iter().zip(&plans) {
            let rec = match c {
                Col::Float(x) if s >= PREFIX && !x[s..e].iter().any(|&v| special(v)) => record(p, &x[s..e]),
                _ => None,
            };
            body.extend(rec.unwrap_or_else(|| d_record(c, s, e)));
        }
        put_uv(&mut out, body.len() as u64);
        out.extend(body);
    }
    Written { bytes: out, modes, header }
}

pub struct Header {
    pub rows: usize,
    pub cols: Vec<(u8, u8, usize, usize)>,
    pub end: usize,
}

pub fn header(b: &[u8], upto: usize) -> Option<Header> {
    if b.get(..4)? != b"LV01" {
        return None;
    }
    let n = u32::from_le_bytes(b.get(4..8)?.try_into().ok()?) as usize;
    let rows = u64::from_le_bytes(b.get(8..16)?.try_into().ok()?) as usize;
    if u32::from_le_bytes(b.get(16..20)?.try_into().ok()?) as usize != BR {
        return None;
    }
    let mut at = 20;
    let mut cols = Vec::with_capacity(n.min(upto));
    for i in 0..n {
        let (k, m) = (*b.get(at)?, *b.get(at + 1)?);
        at += 2;
        let (mut s, mut e) = (at, at);
        if m != 0 {
            let l = get_uv(b, &mut at)? as usize;
            s = at;
            e = at + l;
            at = e;
        }
        if i < upto {
            cols.push((k, m, s, e));
        }
    }
    (at <= b.len()).then_some(Header { rows, cols, end: at })
}

pub enum Ctx {
    Direct,
    Formula(Model),
    Dict(Dict),
}

pub fn ctx(b: &[u8], c: (u8, u8, usize, usize)) -> Option<Ctx> {
    let d = b.get(c.2..c.3)?;
    Some(match c.1 {
        0 => Ctx::Direct,
        1 => Ctx::Formula(repr::model_from(d)?),
        2 => Ctx::Dict(Dict::from_desc(d)?),
        _ => return None,
    })
}

pub fn decode_record(rec: &[u8], n: usize, cx: &Ctx) -> Option<Vec<u64>> {
    let flag = *rec.first()?;
    if flag & 0xf0 == TIME_FLAGS & 0xf0 {
        let mut at = 1;
        let len = get_uv(rec, &mut at)? as usize;
        let p = rec.get(at..at + len)?;
        return if flag == VIEW_FLAGS {
            Some(simple_decompress::<f64>(p).ok()?.into_iter().map(f64::to_bits).collect())
        } else if flag == TIME_FLAGS {
            Some(simple_decompress::<i64>(p).ok()?.into_iter().map(|v| v as u64).collect())
        } else {
            None
        };
    }
    let (m, d) = match cx {
        Ctx::Formula(m) => (Some(*m), None),
        Ctx::Dict(d) => (None, Some(d)),
        Ctx::Direct => return None,
    };
    Some(repr::decode(rec, n, m, d)?.into_iter().map(f64::to_bits).collect())
}

pub fn records(body: &[u8], ncols: usize, upto: usize) -> Option<(usize, Vec<&[u8]>)> {
    let mut at = 0;
    let n = get_uv(body, &mut at)? as usize;
    let mut out = Vec::with_capacity(upto.min(ncols));
    for _ in 0..ncols.min(upto.saturating_add(1)) {
        let s = at;
        at += 1;
        let l = get_uv(body, &mut at)? as usize;
        at += l;
        out.push(body.get(s..at)?);
    }
    Some((n, out))
}

pub fn read_all(b: &[u8]) -> Option<Vec<Vec<u64>>> {
    let h = header(b, usize::MAX)?;
    let ctxs: Vec<Ctx> = h.cols.iter().map(|&c| ctx(b, c)).collect::<Option<_>>()?;
    let mut out: Vec<Vec<u64>> = (0..h.cols.len()).map(|_| Vec::with_capacity(h.rows)).collect();
    let mut at = h.end;
    while at < b.len() {
        let len = get_uv(b, &mut at)? as usize;
        let (n, recs) = records(b.get(at..at + len)?, h.cols.len(), usize::MAX)?;
        for ((r, cx), o) in recs.iter().zip(&ctxs).zip(out.iter_mut()) {
            o.extend(decode_record(r, n, cx)?);
        }
        at += len;
    }
    out.iter().all(|o| o.len() == h.rows).then_some(out)
}

pub fn query(b: &[u8], col: usize, blk: usize) -> Option<(Vec<u64>, usize)> {
    let h = header(b, col + 1)?;
    let cx = ctx(b, h.cols[col])?;
    let mut at = h.end;
    for _ in 0..blk {
        let len = get_uv(b, &mut at)? as usize;
        at += len;
    }
    let walked = at - h.end;
    let len = get_uv(b, &mut at)? as usize;
    let body = b.get(at..at + len)?;
    let (n, recs) = records(body, usize::MAX, col)?;
    let rec = recs.get(col)?;
    let mut frames = repr::uv_len(n as u64) + rec.len();
    for r in &recs[..col] {
        let mut p = 1;
        get_uv(r, &mut p)?;
        frames += p;
    }
    Some((decode_record(rec, n, &cx)?, h.end + walked + repr::uv_len(len as u64) + frames))
}
