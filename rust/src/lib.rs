//! TCZ2: lossless multichannel telemetry codec, native implementation of the format in `src/tcz.py`.
//!
//! The Python module is the reference: files written by either side must decode bit for bit on the other.

pub mod backend;
pub mod encode;
pub mod float;
pub mod predict;

use backend::{Ctx, Reader, PCODEC};
use float::{from_ints, ColType, Column, FLOAT_SCALED};
use predict::{decode_order, evaluate, floor_div, read_plan, round_div, Plan};

pub const MAGIC: &[u8; 4] = b"TCZ2";
pub const CRC: u64 = 1;
pub const FLOAT_VIEW: u8 = 8;
const MAX_COLS: u64 = 1 << 16;

#[derive(Debug)]
pub struct Error(pub String);

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Error {}

pub type Result<T> = std::result::Result<T, Error>;

pub fn err(msg: &str) -> Error {
    Error(msg.to_string())
}

/// Parsed file header plus the location of every block.
pub struct Header<'a> {
    pub rows: usize,
    pub block_rows: usize,
    pub types: Vec<ColType>,
    pub nint: usize,
    pub plan: Plan,
    pub grids: Vec<(i64, i64)>,
    pub order: Vec<usize>,
    pub blocks: Vec<(&'a [u8], usize, usize)>,
    pub header_bytes: usize,
    pub plan_bytes: usize,
    pub checksum: bool,
}

pub fn parse(raw: &[u8]) -> Result<Header<'_>> {
    if raw.len() < 4 || &raw[..4] != MAGIC {
        return Err(err("not a TCZ2 file"));
    }
    let mut r = Reader::new(raw);
    r.pos = 4;
    let (rows, block_rows, ncols, options) = (r.uv()?, r.uv()?, r.uv()?, r.uv()?);
    if block_rows < 1 || ncols > MAX_COLS || options & !CRC != 0 || rows > usize::MAX as u64 {
        return Err(err("invalid header"));
    }
    let mut types = Vec::with_capacity(ncols as usize);
    for _ in 0..ncols {
        let (kind, exp) = (r.byte()?, r.byte()?);
        let (div, flags) = if kind == FLOAT_SCALED { (r.uv()?, r.byte()?) } else { (1, 0) };
        let t = ColType { kind, exp, div, flags };
        t.validate()?;
        types.push(t);
    }
    let nint = types.len() + types.iter().map(|t| t.n_extras()).sum::<usize>();
    let plan_at = r.pos;
    let plan = read_plan(&mut r, nint)?;
    let plan_bytes = r.pos - plan_at;
    let mut grids = Vec::with_capacity(nint);
    for _ in 0..nint {
        let base = r.sv()?;
        let step = r.uv()?;
        if step < 1 || step > i64::MAX as u64 {
            return Err(err("invalid grid"));
        }
        grids.push((base, step as i64));
    }
    let checksum = options & CRC != 0;
    if checksum {
        let end = r.pos;
        let stored = u32::from_le_bytes(r.take(4)?.try_into().unwrap());
        if stored != crc32fast::hash(&raw[..end]) {
            return Err(err("header checksum mismatch"));
        }
    }
    let header_bytes = r.pos;
    let mut blocks = Vec::new();
    let mut start = 0usize;
    while !r.done() {
        let len = r.uv()? as usize;
        let block = r.take(len)?;
        if checksum {
            let stored = u32::from_le_bytes(r.take(4)?.try_into().unwrap());
            if stored != crc32fast::hash(block) {
                return Err(err("block checksum mismatch"));
            }
        }
        let n = Reader::new(block).uv()? as usize;
        if n > block_rows as usize || start + n > rows as usize {
            return Err(err("row count mismatch"));
        }
        blocks.push((block, start, n));
        start += n;
    }
    if start != rows as usize {
        return Err(err("row count mismatch"));
    }
    let order = decode_order(&plan);
    Ok(Header {
        rows: rows as usize,
        block_rows: block_rows as usize,
        types,
        nint,
        plan,
        grids,
        order,
        blocks,
        header_bytes,
        plan_bytes,
        checksum,
    })
}

/// Decode one block into `out[c]` (one slice of the block's length per internal channel).
fn decode_block(h: &Header, block: &[u8], out: &mut [&mut [i64]], ctx: &mut Ctx, pred: &mut Vec<i64>) -> Result<usize> {
    let mut r = Reader::new(block);
    let rows = r.uv()? as usize;
    let mut payload_bytes = 0;
    for &c in &h.order {
        let flags = r.byte()?;
        let (used, default, backend, order) = (flags >> 7, (flags >> 6) & 1, (flags >> 4) & 3, flags & 15);
        let (base, step) = if default == 1 {
            h.grids[c]
        } else {
            let base = r.sv()?;
            let step = r.uv()?;
            if step < 1 || step > i64::MAX as u64 {
                return Err(err("invalid step"));
            }
            (base, step as i64)
        };
        let len = r.uv()? as usize;
        let payload = r.take(len)?;
        payload_bytes += len;
        if order == FLOAT_VIEW {
            if backend != PCODEC || used == 1 || (base, step) != (0, 1) {
                return Err(err("invalid float channel"));
            }
            let mut f = vec![0f64; rows];
            backend::pco_into(payload, &mut f)?;
            for (o, x) in out[c].iter_mut().zip(f) {
                *o = x.to_bits() as i64;
            }
            continue;
        }
        if order > 2 {
            return Err(err("invalid delta order"));
        }
        ctx.decompress(backend, order, payload, out[c])?;
        if used == 0 {
            if (base, step) != (0, 1) {
                for x in out[c].iter_mut() {
                    *x = base.wrapping_add(step.wrapping_mul(*x));
                }
            }
            continue;
        }
        let p = h.plan[c].as_ref().ok_or_else(|| err("block uses a predictor the file does not define"))?;
        pred.resize(rows, 0);
        {
            let src: Vec<&[i64]> = p.sources.iter().map(|&s| &*out[s]).collect();
            evaluate(p, &src, pred);
        }
        for (x, &pv) in out[c].iter_mut().zip(pred.iter()) {
            let snapped = base.wrapping_add(step.wrapping_mul(round_div(pv.wrapping_sub(base), step)));
            *x = snapped.wrapping_add(step.wrapping_mul(*x));
        }
    }
    if !r.done() {
        return Err(err("trailing bytes in block"));
    }
    Ok(payload_bytes)
}

/// Decode the blocks `range` of the file into per-channel slices covering exactly those rows.
fn decode_range(h: &Header, range: std::ops::Range<usize>, mut chans: Vec<&mut [i64]>) -> Result<usize> {
    let mut ctx = Ctx::new()?;
    let mut pred = Vec::new();
    let first = h.blocks[range.start].1;
    let mut payload = 0;
    for &(block, start, n) in &h.blocks[range] {
        let mut parts: Vec<&mut [i64]> = chans.iter_mut().map(|c| &mut c[start - first..start - first + n]).collect();
        payload += decode_block(h, block, &mut parts, &mut ctx, &mut pred)?;
    }
    Ok(payload)
}

/// Internal int64 channels of the whole file; `threads` > 1 decodes blocks in parallel.
pub fn decode_internal(h: &Header, threads: usize) -> Result<(Vec<Vec<i64>>, usize)> {
    let mut chans: Vec<Vec<i64>> = Vec::with_capacity(h.nint);
    for _ in 0..h.nint {
        let mut v = Vec::new();
        v.try_reserve_exact(h.rows).map_err(|_| err("file too large for memory"))?;
        v.resize(h.rows, 0);
        chans.push(v);
    }
    let nb = h.blocks.len();
    if nb == 0 {
        return Ok((chans, 0));
    }
    let threads = threads.clamp(1, nb);
    let per = nb.div_ceil(threads);
    let ranges: Vec<std::ops::Range<usize>> = (0..nb).step_by(per).map(|s| s..(s + per).min(nb)).collect();
    let mut pieces: Vec<Vec<&mut [i64]>> = ranges.iter().map(|_| Vec::with_capacity(h.nint)).collect();
    for ch in chans.iter_mut() {
        let mut rest: &mut [i64] = ch.as_mut_slice();
        for (i, rg) in ranges.iter().enumerate() {
            let rows: usize = h.blocks[rg.clone()].iter().map(|b| b.2).sum();
            let (head, tail) = std::mem::take(&mut rest).split_at_mut(rows);
            pieces[i].push(head);
            rest = tail;
        }
    }
    let payload = if ranges.len() == 1 {
        decode_range(h, ranges[0].clone(), pieces.pop().unwrap())?
    } else {
        std::thread::scope(|s| {
            let jobs: Vec<_> = ranges.iter().cloned().zip(pieces).map(|(rg, p)| s.spawn(move || decode_range(h, rg, p))).collect();
            jobs.into_iter().map(|j| j.join().unwrap_or_else(|_| Err(err("decoder thread panicked")))).sum::<Result<usize>>()
        })?
    };
    Ok((chans, payload))
}

#[derive(Debug, Default, Clone, Copy)]
pub struct Stats {
    pub header: usize,
    pub plan: usize,
    pub checksum: usize,
    pub payload: usize,
    pub block_framing: usize,
}

pub fn decode_with(raw: &[u8], threads: usize) -> Result<(Vec<Column>, Stats)> {
    let h = parse(raw)?;
    let (chans, payload) = decode_internal(&h, threads)?;
    let crc = if h.checksum { 4 } else { 0 };
    let stats = Stats {
        header: h.header_bytes - h.plan_bytes - crc,
        plan: h.plan_bytes,
        checksum: crc * (1 + h.blocks.len()),
        payload,
        block_framing: raw.len() - h.header_bytes - payload - crc * h.blocks.len(),
    };
    let ncols = h.types.len();
    let mut extra = ncols;
    let mut chans: Vec<Option<Vec<i64>>> = chans.into_iter().map(Some).collect();
    let mut cols = Vec::with_capacity(ncols);
    for (i, t) in h.types.iter().enumerate() {
        let ne = t.n_extras();
        let ex: Vec<Vec<i64>> = (extra..extra + ne).map(|j| chans[j].take().unwrap_or_default()).collect();
        extra += ne;
        let refs: Vec<&[i64]> = ex.iter().map(|v| v.as_slice()).collect();
        cols.push(from_ints(t, chans[i].take().unwrap_or_default(), &refs)?);
    }
    Ok((cols, stats))
}

pub fn decode(raw: &[u8]) -> Result<Vec<Column>> {
    Ok(decode_with(raw, 1)?.0)
}

pub(crate) fn snap_residual(target: &[i64], pred: &[i64], base: i64, step: i64) -> Vec<i64> {
    target
        .iter()
        .zip(pred)
        .map(|(&t, &p)| {
            let snapped = base.wrapping_add(step.wrapping_mul(round_div(p.wrapping_sub(base), step)));
            floor_div(t.wrapping_sub(snapped), step)
        })
        .collect()
}
