//! LV01 block representations and their decoders.

use crate::model::Model;
use crate::pack;
use pco::standalone::{simple_compress, simple_decompress};
use pco::ChunkConfig;

pub const FORMULA: u8 = 0x80;
pub const DICT: u8 = 0x90;
pub const PCO_CODES: u8 = 1;

pub fn put_uv(buf: &mut Vec<u8>, mut x: u64) {
    while x >= 0x80 {
        buf.push(x as u8 | 0x80);
        x >>= 7;
    }
    buf.push(x as u8);
}

pub fn uv_len(x: u64) -> usize {
    let mut v = Vec::new();
    put_uv(&mut v, x);
    v.len()
}

pub fn get_uv(b: &[u8], at: &mut usize) -> Option<u64> {
    let (mut x, mut s) = (0u64, 0u32);
    loop {
        let c = *b.get(*at)?;
        *at += 1;
        if s >= 64 {
            return None;
        }
        x |= ((c & 0x7f) as u64) << s;
        if c < 0x80 {
            return Some(x);
        }
        s += 7;
    }
}

pub fn pco_f64(v: &[f64]) -> Vec<u8> {
    simple_compress(v, &ChunkConfig::default()).expect("pco f64")
}

fn codes(c: &[i32], which: u8) -> (u8, Vec<u8>) {
    let mut p = Vec::new();
    pack::pack(c, &mut p);
    if which == 1 {
        return (0, p);
    }
    let q = simple_compress(c, &ChunkConfig::default()).expect("pco i32");
    if which == 2 || q.len() < p.len() {
        (PCO_CODES, q)
    } else {
        (0, p)
    }
}

fn frame(flag: u8, body: Vec<u8>) -> Vec<u8> {
    let mut r = vec![flag];
    put_uv(&mut r, body.len() as u64);
    r.extend(body);
    r
}

fn body(exc: &[(u8, u64)], c: &[i32], which: u8) -> (u8, Vec<u8>) {
    let mut b = Vec::new();
    put_uv(&mut b, exc.len() as u64);
    for &(j, w) in exc {
        b.push(j);
        b.extend(w.to_le_bytes());
    }
    let (kind, z) = codes(c, which);
    b.extend(z);
    (kind, b)
}

pub fn formula(m: Model, x: &[f64], which: u8) -> (Vec<u8>, usize) {
    let (mut exc, mut c, mut prev) = (Vec::new(), Vec::with_capacity(x.len()), 0i32);
    for (j, &v) in x.iter().enumerate() {
        let k = m.k(v);
        if m.y(k).to_bits() == v.to_bits() {
            prev = k;
        } else {
            exc.push((j as u8, v.to_bits()));
        }
        c.push(prev);
    }
    let (kind, b) = body(&exc, &c, which);
    (frame(FORMULA | kind, b), exc.len())
}

pub struct Dict {
    pub vals: Vec<f64>,
    bits: Vec<u64>,
}

impl Dict {
    pub fn new(mut vals: Vec<f64>) -> Dict {
        vals.sort_unstable_by(f64::total_cmp);
        vals.dedup_by(|a, b| a.to_bits() == b.to_bits());
        let bits = vals.iter().map(|v| v.to_bits()).collect();
        Dict { vals, bits }
    }
    fn find(&self, v: f64) -> Option<i32> {
        self.vals.binary_search_by(|a| a.total_cmp(&v)).ok().filter(|&i| self.bits[i] == v.to_bits()).map(|i| i as i32)
    }
    pub fn desc(&self) -> Vec<u8> {
        let raw: Vec<u8> = self.bits.iter().flat_map(|b| b.to_le_bytes()).collect();
        let (kind, p) = if self.vals.is_empty() { (0, raw) } else {
            let c = pco_f64(&self.vals);
            if c.len() < raw.len() { (1, c) } else { (0, raw) }
        };
        let mut d = vec![kind];
        put_uv(&mut d, p.len() as u64);
        d.extend(p);
        d
    }
    pub fn from_desc(d: &[u8]) -> Option<Dict> {
        let mut at = 1;
        let n = get_uv(d, &mut at)? as usize;
        let p = d.get(at..at + n)?;
        let vals: Vec<f64> = if d[0] == 1 { simple_decompress(p).ok()? } else {
            p.chunks_exact(8).map(|w| f64::from_bits(u64::from_le_bytes(w.try_into().unwrap()))).collect()
        };
        (at + n == d.len()).then(|| Dict::new(vals))
    }
}

pub fn dict(d: &Dict, x: &[f64], which: u8) -> (Vec<u8>, usize) {
    let (mut exc, mut c, mut prev) = (Vec::new(), Vec::with_capacity(x.len()), 0i32);
    for (j, &v) in x.iter().enumerate() {
        match d.find(v) {
            Some(i) => prev = i,
            None => exc.push((j as u8, v.to_bits())),
        }
        c.push(prev);
    }
    let (kind, b) = body(&exc, &c, which);
    (frame(DICT | kind, b), exc.len())
}

pub fn decode(rec: &[u8], n: usize, m: Option<Model>, d: Option<&Dict>) -> Option<Vec<f64>> {
    let flag = *rec.first()?;
    let mut at = 1;
    let len = get_uv(rec, &mut at)? as usize;
    let b = rec.get(at..at + len)?;
    if at + len != rec.len() {
        return None;
    }
    let mut p = 0;
    let ne = get_uv(b, &mut p)? as usize;
    let exc = b.get(p..p + 9 * ne)?;
    let z = &b[p + 9 * ne..];
    let c: Vec<i32> = if flag & PCO_CODES != 0 { simple_decompress(z).ok()? } else { pack::unpack(z, n)? };
    if c.len() != n {
        return None;
    }
    let mut patched = vec![false; n];
    for e in exc.chunks_exact(9) {
        *patched.get_mut(e[0] as usize)? = true;
    }
    let mut out: Vec<f64> = match flag & 0xf0 {
        FORMULA => { let m = m?; c.iter().map(|&k| m.y(k)).collect() }
        DICT => {
            let d = d?;
            c.iter().zip(&patched).map(|(&i, &p)| if p { Some(0.0) } else { d.vals.get(i as usize).copied() }).collect::<Option<_>>()?
        }
        _ => return None,
    };
    for e in exc.chunks_exact(9) {
        out[e[0] as usize] = f64::from_bits(u64::from_le_bytes(e[1..9].try_into().unwrap()));
    }
    Some(out)
}

pub fn model_desc(m: Model) -> Vec<u8> {
    [m.p, m.q, m.offset as u32, m.digits].iter().flat_map(|v| v.to_le_bytes()).collect()
}

pub fn model_from(d: &[u8]) -> Option<Model> {
    let w = |i: usize| d.get(4 * i..4 * i + 4).map(|s| u32::from_le_bytes(s.try_into().unwrap()));
    (d.len() == 16).then_some(())?;
    Some(Model { p: w(0)?, q: w(1)?, offset: w(2)? as i32, digits: w(3)? })
}
