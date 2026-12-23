//! Coverage and block costs for each representation.

use crate::io::{Col, Listing};
use crate::model::{learn, Model};
use crate::repr::{self, Dict};
use std::collections::HashMap;
use std::fmt::Write;

pub const BR: usize = 256;
pub const TRAIN: usize = 4096;
pub const PREFIX: usize = 8192;
pub const NEG_ZERO: u64 = 0x8000_0000_0000_0000;
pub const VIEW_FLAGS: u8 = 1 << 6 | 2 << 4 | 8;
pub const TIME_FLAGS: u8 = 1 << 6 | 2 << 4;
pub const RANKS: [u32; 3] = [2, 4, 8];

pub fn special(v: f64) -> bool {
    !v.is_finite() || v.to_bits() == NEG_ZERO
}

pub fn learnable(v: f64) -> bool {
    v.is_finite() && (v.is_normal() || v.to_bits() == 0)
}

pub fn learn_on(x: &[f64]) -> Option<Model> {
    let v: Vec<f64> = x.iter().copied().filter(|&v| learnable(v)).collect();
    learn(&v)
}

pub fn kinds(x: &[f64]) -> [usize; 6] {
    let mut k = [0; 6];
    for &v in x {
        let b = v.to_bits();
        let i = match () {
            _ if v.is_nan() && b & !(1 << 63) == 0x7FF8_0000_0000_0000 => 0,
            _ if v.is_nan() => 1,
            _ if v == f64::INFINITY => 2,
            _ if v == f64::NEG_INFINITY => 3,
            _ if b == NEG_ZERO => 4,
            _ if v != 0.0 && !v.is_normal() => 5,
            _ => continue,
        };
        k[i] += 1;
    }
    k
}

pub fn check_direct(cols: &[Col], d: &Listing) -> Result<usize, String> {
    let rows = cols[0].len();
    if d.nch != cols.len() || d.recs.len() != rows.div_ceil(BR) * d.nch {
        return Err("listing grid differs from the input".into());
    }
    let cfg = pco::ChunkConfig::default();
    let mut checked = 0;
    for (b, s) in (0..rows).step_by(BR).enumerate() {
        let e = (s + BR).min(rows);
        for (ch, c) in cols.iter().enumerate() {
            let (len, flags) = match c {
                Col::Int(v) => (pco::standalone::simple_compress(&v[s..e], &cfg).unwrap().len(), TIME_FLAGS),
                Col::Float(v) => (repr::pco_f64(&v[s..e]).len(), VIEW_FLAGS),
            };
            let r = d.get(b, ch);
            if r.flags != flags || r.payload_len != len || r.rec_len != 1 + repr::uv_len(len as u64) + len {
                return Err(format!("direct record differs at block {b} channel {ch}"));
            }
            checked += 1;
        }
    }
    Ok(checked)
}

fn verify(rec: &[u8], x: &[f64], m: Option<Model>, d: Option<&Dict>, what: &str) -> Result<usize, String> {
    let y = repr::decode(rec, x.len(), m, d).ok_or(format!("{what}: record does not decode"))?;
    if y.iter().zip(x).any(|(a, b)| a.to_bits() != b.to_bits()) {
        return Err(format!("{what}: decoded bits differ"));
    }
    Ok(rec.len())
}

fn model_json(m: Option<Model>) -> String {
    m.map_or("null".into(), |m| format!("[{},{},{},{}]", m.p, m.q, m.offset, m.digits))
}

pub fn column(ch: usize, x: &[f64], d: &Listing, out: &mut String, records: &mut usize) -> Result<String, String> {
    let rows = x.len();
    let nb = rows.div_ceil(BR);
    let clean: Vec<bool> = (0..nb).map(|b| b * BR >= PREFIX && !x[b * BR..(b * BR + BR).min(rows)].iter().any(|&v| special(v))).collect();
    let test: Vec<f64> = (0..nb).filter(|&b| clean[b]).flat_map(|b| x[b * BR..(b * BR + BR).min(rows)].iter().copied()).collect();
    let f = learn_on(&x[..TRAIN.min(rows)]);
    let fs = learn_on(&test);
    let mut freq: HashMap<u64, u32> = HashMap::new();
    test.iter().for_each(|v| *freq.entry(v.to_bits()).or_default() += 1);
    let pick = |r: u32| Dict::new(freq.iter().filter(|e| *e.1 >= r).map(|e| f64::from_bits(*e.0)).collect());
    let dicts = [pick(1), pick(RANKS[0]), pick(RANKS[1]), pick(RANKS[2])];
    let descs: Vec<usize> = dicts.iter().map(|q| q.desc().len()).collect();
    for (q, n) in dicts.iter().zip(&descs) {
        let back = Dict::from_desc(&q.desc()).ok_or("dictionary description")?;
        if back.vals.iter().zip(&q.vals).any(|(a, b)| a.to_bits() != b.to_bits()) || back.vals.len() != q.vals.len() || *n == 0 {
            return Err(format!("dictionary description of column {ch} does not round-trip"));
        }
    }
    let mut prefix_ok = 0;
    for b in 0..nb {
        let blk = &x[b * BR..(b * BR + BR).min(rows)];
        let class = if b * BR < PREFIX { 0 } else if clean[b] { 2 } else { 1 };
        write!(out, "{ch}\t{b}\t{}\t{class}\t{}", blk.len(), d.get(b, ch).rec_len).unwrap();
        if class != 2 {
            prefix_ok += (class == 0 && !blk.iter().any(|&v| special(v))) as usize;
            out.push_str("\t-1\t-1\t-1\t-1\t-1\t-1\t-1\t-1\t-1\t-1\t-1\t-1\t-1\n");
            continue;
        }
        let mut cost = [-1i64; 7];
        let mut exc = [-1i64; 6];
        if let Some(m) = f {
            for (i, which) in [(0, 1u8), (1, 2)] {
                let (r, e) = repr::formula(m, blk, which);
                cost[i] = verify(&r, blk, Some(m), None, "formula")? as i64;
                exc[0] = e as i64;
            }
        }
        if let Some(m) = fs {
            let (r, e) = repr::formula(m, blk, 0);
            cost[2] = verify(&r, blk, Some(m), None, "post-hoc formula")? as i64;
            exc[1] = e as i64;
        }
        for (i, q) in dicts.iter().enumerate() {
            let (r, e) = repr::dict(q, blk, 0);
            cost[3 + i] = verify(&r, blk, None, Some(q), "dictionary")? as i64;
            exc[2 + i] = e as i64;
        }
        *records += 2 + (f.is_some() as usize) * 2 + fs.is_some() as usize + 4;
        for v in cost.iter().chain(&exc) {
            write!(out, "\t{v}").unwrap();
        }
        out.push('\n');
    }
    let k = kinds(x);
    let train_vals = x[..TRAIN.min(rows)].iter().filter(|&&v| learnable(v)).count();
    Ok(format!(
        "{{\"ch\":{ch},\"rows\":{rows},\"kinds\":{k:?},\"train_values\":{train_vals},\"F\":{},\"Fstar\":{},\"test_values\":{},\"distinct\":{},\"dict_sizes\":[{},{},{},{}],\"dict_desc\":{descs:?},\"clean_test_blocks\":{},\"clean_prefix_blocks\":{prefix_ok}}}",
        model_json(f), model_json(fs), test.len(), freq.len(), dicts[0].vals.len(), dicts[1].vals.len(), dicts[2].vals.len(),
        dicts[3].vals.len(), clean.iter().filter(|&&c| c).count()
    ))
}

pub const BLOCK_HEADER: &str = "ch\tblock\trows\tclass\td\tf_pack\tf_pco\tfstar\tdict\tr2\tr4\tr8\te_f\te_fstar\te_dict\te_r2\te_r4\te_r8\n";
