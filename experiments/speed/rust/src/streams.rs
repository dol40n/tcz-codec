//! TCZ2 stream compression and backend selection.

use crate::backend::{delta, rice_encode, varints, CONST, PCODEC, RICE, ZSTD};
use crate::counters::{bump, CONST_STREAM, CONTEST, PCO_CONTEST, RICE0, ZSTD0};
use crate::encode::{Options, GATED};
use crate::{err, Result};

pub const BACKEND3_K: u8 = 10;
pub const BACKEND3_R: u8 = 11;

fn orders(allow: &[u8]) -> Result<&'static [u8]> {
    match (allow.contains(&BACKEND3_K), allow.contains(&BACKEND3_R)) {
        (false, false) => Ok(&[0, 1, 2]),
        (true, false) if !allow.contains(&GATED) => Ok(&[1]),
        (false, true) if !allow.contains(&GATED) => Ok(&[0]),
        _ => Err(err("BACKEND-3 menus exclude each other and the Zstd gate")),
    }
}

pub(crate) fn with_menu(o: &Options, menu: u8) -> Options {
    let mut allow = o.allow.clone();
    allow.push(menu);
    Options { block_rows: o.block_rows, level: o.level, allow, use_grid: o.use_grid, checksum: o.checksum, learn_rows: o.learn_rows, threads: o.threads }
}

pub(crate) struct Streams {
    zstd: zstd::bulk::Compressor<'static>,
    fast: zstd::bulk::Compressor<'static>,
    level: i32,
}

impl Streams {
    pub(crate) fn compress(&mut self, values: &[i64], allow: &[u8]) -> Result<(u8, u8, Vec<u8>)> {
        if values.iter().all(|&v| v == 0) {
            bump(CONST_STREAM);
            return Ok((CONST, 0, vec![]));
        }
        bump(CONTEST);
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
        for &order in orders(allow)? {
            let d = delta(values, order);
            if allow.contains(&ZSTD) && pick.is_none_or(|p| p == order) {
                bump(ZSTD0 + order as usize);
                let z = self.zstd.compress(&varints(&d)).map_err(|e| err(&format!("zstd: {e}")))?;
                offer((ZSTD, order, z));
            }
            if allow.contains(&RICE) {
                bump(RICE0 + order as usize);
                offer((RICE, order, rice_encode(&d)));
            }
        }
        if allow.contains(&PCODEC) {
            bump(PCO_CONTEST);
            let p = pco::standalone::simple_compress(values, &pco::ChunkConfig::default()).map_err(|e| err(&format!("pcodec: {e}")))?;
            offer((PCODEC, 0, p));
        }
        best.ok_or_else(|| err("no usable backend"))
    }
}

pub(crate) fn new_streams(o: &Options) -> Result<Streams> {
    let mut zstd = zstd::bulk::Compressor::new(o.level).map_err(|e| err(&format!("zstd: {e}")))?;
    zstd.include_checksum(false).map_err(|e| err(&format!("zstd: {e}")))?;
    zstd.include_contentsize(true).map_err(|e| err(&format!("zstd: {e}")))?;
    let mut fast = zstd::bulk::Compressor::new(3).map_err(|e| err(&format!("zstd: {e}")))?;
    fast.include_checksum(false).map_err(|e| err(&format!("zstd: {e}")))?;
    fast.include_contentsize(true).map_err(|e| err(&format!("zstd: {e}")))?;
    Ok(Streams { zstd, fast, level: o.level })
}
