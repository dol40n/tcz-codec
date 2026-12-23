//! Experimental TCZP container: in each block, the residual streams of channels with a similar
//! scale are compressed as one pooled stream when that is smaller. Native port of `experiments/tczp/pool.py`,
//! the reference: both write the same bytes and read each other's files. Not TCZ2: TCZ2 decoders reject it,
//! and the TCZ2 crate is used unchanged.
//!
//! Layout: b"TCZP", uv(len h), h = TCZ2 header without checksum, uv(G), uv class per internal channel, then
//! per block uv(len) and: uv(rows), flags and grid of every channel in decode order, one byte (0: no pools),
//! if 1 a tag (SEPARATE or the pooled backend) per class with two or more members, then uv(len) + payload of
//! each channel not in a pooled class, then uv(len) + payload of each pooled class. Members of a class are
//! its channels in decode order whose record is Zstd, Rice or Pcodec; a pool is their delta streams in turn.

use tcz::backend::{delta, put_uv, rice_encode, undelta, varints, Ctx, Reader, CONST, PCODEC, RICE, ZSTD};
use tcz::float::{from_ints, ColType, Column, FLOAT_SCALED};
use tcz::predict::{decode_order, evaluate, read_plan, round_div, Plan};
use tcz::{err, Result, FLOAT_VIEW};

pub mod v2;

pub const MAGIC: &[u8; 4] = b"TCZP";
pub const SEPARATE: u8 = 255;
const MAX_CLASSES: u64 = 64;
const MAX_COLS: u64 = 1 << 16;

pub struct Head {
    pub rows: usize,
    pub block_rows: usize,
    pub types: Vec<ColType>,
    pub nint: usize,
    pub plan: Plan,
    pub grids: Vec<(i64, i64)>,
    pub order: Vec<usize>,
}

fn grid_pair(r: &mut Reader) -> Result<(i64, i64)> {
    let base = r.sv()?;
    let step = r.uv()?;
    if step < 1 || step > i64::MAX as u64 {
        return Err(err("invalid grid"));
    }
    Ok((base, step as i64))
}

/// A TCZ2 header without checksum that fills `h` exactly.
pub fn parse_head(h: &[u8]) -> Result<Head> {
    if h.len() < 4 || &h[..4] != tcz::MAGIC {
        return Err(err("invalid TCZ2 header"));
    }
    let mut r = Reader::new(h);
    r.pos = 4;
    let (rows, block_rows, ncols, options) = (r.uv()?, r.uv()?, r.uv()?, r.uv()?);
    if block_rows < 1 || ncols > MAX_COLS || options != 0 || rows > usize::MAX as u64 || block_rows > usize::MAX as u64 {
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
    let plan = read_plan(&mut r, nint)?;
    let grids = (0..nint).map(|_| grid_pair(&mut r)).collect::<Result<Vec<_>>>()?;
    if !r.done() {
        return Err(err("invalid TCZ2 header"));
    }
    let order = decode_order(&plan);
    Ok(Head { rows: rows as usize, block_rows: block_rows as usize, types, nint, plan, grids, order })
}

/// One channel's record in a TCZ2 block.
struct Rec<'a> {
    c: usize,
    flags: u8,
    grid: &'a [u8],
    payload: &'a [u8],
}

fn records<'a>(block: &'a [u8], order: &[usize]) -> Result<(usize, Vec<Rec<'a>>)> {
    let mut r = Reader::new(block);
    let rows = r.uv()? as usize;
    let mut out = Vec::with_capacity(order.len());
    for &c in order {
        let flags = r.byte()?;
        let at = r.pos;
        if (flags >> 6) & 1 == 0 {
            grid_pair(&mut r)?;
        }
        let grid = &r.raw[at..r.pos];
        let len = r.uv()? as usize;
        out.push(Rec { c, flags, grid, payload: r.take(len)? });
    }
    if !r.done() {
        return Err(err("trailing bytes in block"));
    }
    Ok((rows, out))
}

pub fn poolable(flags: u8) -> bool {
    flags & 15 != FLOAT_VIEW && (flags >> 4) & 3 != CONST
}

/// The delta stream a record holds.
fn stream(ctx: &mut Ctx, flags: u8, payload: &[u8], rows: usize) -> Result<Vec<i64>> {
    let order = flags & 15;
    if order > 2 {
        return Err(err("invalid delta order"));
    }
    let mut v = vec![0i64; rows];
    ctx.decompress((flags >> 4) & 3, order, payload, &mut v)?;
    Ok(delta(&v, order))
}

/// numpy's pairwise float64 sum (`np.mean` of a list), so classes match the reference to the bit.
fn pairwise_sum(a: &[f64]) -> f64 {
    let n = a.len();
    if n < 8 {
        return a.iter().fold(0.0, |s, &x| s + x);
    }
    if n <= 128 {
        let mut r = [0f64; 8];
        r.copy_from_slice(&a[..8]);
        let mut i = 8;
        while i < n - n % 8 {
            for j in 0..8 {
                r[j] += a[i + j];
            }
            i += 8;
        }
        let mut res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        for &x in &a[i..] {
            res += x;
        }
        return res;
    }
    let half = n / 2 - (n / 2) % 8;
    pairwise_sum(&a[..half]) + pairwise_sum(&a[half..])
}

/// `np.median(np.abs(v))` for int64 `v`.
fn median_abs(v: &[i64]) -> f64 {
    let mut a: Vec<i64> = v.iter().map(|x| x.wrapping_abs()).collect();
    let n = a.len();
    if n == 0 {
        return f64::NAN;
    }
    let (_, &mut hi, _) = a.select_nth_unstable(n / 2);
    if n % 2 == 1 {
        return hi as f64;
    }
    let lo = *a[..n / 2].iter().max().unwrap();
    (lo as f64 + hi as f64) / 2.0
}

/// Class = half the rounded mean log2(1 + median |delta stream|) over the blocks in the first rows; 0 never pools.
fn classes(parsed: &[(usize, Vec<Rec>)], streams: &[Vec<Option<Vec<i64>>>], nint: usize, learn_rows: usize) -> Vec<u64> {
    let mut seen: Vec<Vec<f64>> = vec![Vec::new(); nint];
    let mut rows = 0;
    for ((n, recs), st) in parsed.iter().zip(streams) {
        if rows >= learn_rows {
            break;
        }
        rows += n;
        for (rec, s) in recs.iter().zip(st) {
            if let Some(s) = s {
                seen[rec.c].push((1.0 + median_abs(s)).log2());
            }
        }
    }
    seen.iter()
        .map(|v| {
            if v.is_empty() {
                return 0;
            }
            let m = (pairwise_sum(v) / v.len() as f64).round_ties_even();
            if m.is_finite() && m >= 0.0 { (m as u64) / 2 + 1 } else { 0 }
        })
        .collect()
}

pub struct Packer {
    zstd: zstd::bulk::Compressor<'static>,
}

impl Packer {
    pub fn new(level: i32) -> Result<Self> {
        let mut zstd = zstd::bulk::Compressor::new(level).map_err(|e| err(&format!("zstd: {e}")))?;
        zstd.include_checksum(false).map_err(|e| err(&format!("zstd: {e}")))?;
        zstd.include_contentsize(true).map_err(|e| err(&format!("zstd: {e}")))?;
        Ok(Packer { zstd })
    }

    /// Smallest of Zstd, Rice and Pcodec; the first wins a tie.
    fn pack(&mut self, values: &[i64]) -> Result<(u8, Vec<u8>)> {
        let mut best = (ZSTD, self.zstd.compress(&varints(values)).map_err(|e| err(&format!("zstd: {e}")))?);
        let rice = rice_encode(values);
        if rice.len() < best.1.len() {
            best = (RICE, rice);
        }
        let p = pco::standalone::simple_compress(values, &pco::ChunkConfig::default()).map_err(|e| err(&format!("pcodec: {e}")))?;
        if p.len() < best.1.len() {
            best = (PCODEC, p);
        }
        Ok(best)
    }
}

fn uv_len(n: usize) -> usize {
    let mut v = Vec::new();
    put_uv(&mut v, n as u64);
    v.len()
}

#[derive(Debug, Default, Clone, Copy)]
pub struct Info {
    pub tcz2_bytes: usize,
    pub blocks: usize,
    pub pooled_blocks: usize,
    pub classes: usize,
}

fn pool_block(rows: usize, recs: &[Rec], st: &[Option<Vec<i64>>], cls: &[u64], groups: usize, packer: &mut Packer) -> Result<(Vec<u8>, bool)> {
    let mut members: Vec<Vec<usize>> = vec![Vec::new(); groups];
    for (i, s) in st.iter().enumerate() {
        if s.is_some() {
            members[cls[recs[i].c] as usize].push(i);
        }
    }
    let mut tags = vec![SEPARATE; groups];
    let mut pools = Vec::new();
    for g in 0..groups {
        if members[g].len() < 2 {
            continue;
        }
        let joined: Vec<i64> = members[g].iter().flat_map(|&i| st[i].as_ref().unwrap().iter().copied()).collect();
        let (tag, payload) = packer.pack(&joined)?;
        let apart: usize = members[g].iter().map(|&i| recs[i].payload.len() + uv_len(recs[i].payload.len())).sum();
        if payload.len() + uv_len(payload.len()) < apart {
            tags[g] = tag;
            put_uv(&mut pools, payload.len() as u64);
            pools.extend_from_slice(&payload);
        }
    }
    let any = tags.iter().any(|&t| t != SEPARATE);
    let mut body = Vec::new();
    put_uv(&mut body, rows as u64);
    for r in recs {
        body.push(r.flags);
        body.extend_from_slice(r.grid);
    }
    body.push(any as u8);
    if any {
        body.extend((0..groups).filter(|&g| members[g].len() >= 2).map(|g| tags[g]));
    }
    for (r, s) in recs.iter().zip(st) {
        if !(s.is_some() && tags[cls[r.c] as usize] != SEPARATE) {
            put_uv(&mut body, r.payload.len() as u64);
            body.extend_from_slice(r.payload);
        }
    }
    body.extend_from_slice(&pools);
    Ok((body, any))
}

/// Repack a TCZ2 file without checksums as TCZP; pools use Zstd at `level`, Rice or Pcodec.
pub fn from_tcz2(raw: &[u8], level: i32, learn_rows: usize, threads: usize) -> Result<(Vec<u8>, Info)> {
    let h = tcz::parse(raw)?;
    if h.checksum {
        return Err(err("checksummed TCZ2 files are not supported here"));
    }
    let start = h.header_bytes;
    let parsed = h.blocks.iter().map(|b| records(b.0, &h.order)).collect::<Result<Vec<_>>>()?;
    let decode = |range: &[(usize, Vec<Rec>)]| -> Result<Vec<Vec<Option<Vec<i64>>>>> {
        let mut ctx = Ctx::new()?;
        range.iter().map(|(n, recs)| {
            recs.iter().map(|r| if poolable(r.flags) { stream(&mut ctx, r.flags, r.payload, *n).map(Some) } else { Ok(None) }).collect()
        }).collect()
    };
    let threads = threads.clamp(1, parsed.len().max(1));
    let per = parsed.len().div_ceil(threads).max(1);
    let streams: Vec<Vec<Option<Vec<i64>>>> = if threads == 1 {
        decode(&parsed)?
    } else {
        std::thread::scope(|sc| {
            let jobs: Vec<_> = parsed.chunks(per).map(|r| sc.spawn(move || decode(r))).collect();
            jobs.into_iter().map(|j| j.join().map_err(|_| err("thread panicked"))?).collect::<Result<Vec<_>>>()
        })?.into_iter().flatten().collect()
    };
    let cls = classes(&parsed, &streams, h.nint, learn_rows);
    let groups = cls.iter().copied().max().unwrap_or(0) as usize + 1;
    let mut out = MAGIC.to_vec();
    put_uv(&mut out, start as u64);
    out.extend_from_slice(&raw[..start]);
    put_uv(&mut out, groups as u64);
    for &g in &cls {
        put_uv(&mut out, g);
    }
    let work: Vec<(&(usize, Vec<Rec>), &Vec<Option<Vec<i64>>>)> = parsed.iter().zip(&streams).collect();
    let cls_ref = &cls;
    let pack = |range: &[(&(usize, Vec<Rec>), &Vec<Option<Vec<i64>>>)]| -> Result<Vec<(Vec<u8>, bool)>> {
        let mut packer = Packer::new(level)?;
        range.iter().map(|((n, recs), st)| pool_block(*n, recs, st, cls_ref, groups, &mut packer)).collect()
    };
    let bodies: Vec<(Vec<u8>, bool)> = if threads == 1 {
        pack(&work)?
    } else {
        std::thread::scope(|sc| {
            let jobs: Vec<_> = work.chunks(per).map(|r| sc.spawn(move || pack(r))).collect();
            jobs.into_iter().map(|j| j.join().map_err(|_| err("thread panicked"))?).collect::<Result<Vec<_>>>()
        })?.into_iter().flatten().collect()
    };
    let mut info = Info { tcz2_bytes: raw.len(), blocks: parsed.len(), pooled_blocks: 0, classes: groups };
    for (body, any) in bodies {
        info.pooled_blocks += any as usize;
        put_uv(&mut out, body.len() as u64);
        out.extend_from_slice(&body);
    }
    Ok((out, info))
}

/// Parsed TCZP file: TCZ2 header, class map and the blocks with their first row and row count.
pub struct File<'a> {
    pub head: Head,
    pub cls: Vec<usize>,
    pub groups: usize,
    pub blocks: Vec<(&'a [u8], usize, usize)>,
    pub header_bytes: usize,
}

pub fn parse(raw: &[u8]) -> Result<File<'_>> {
    if raw.len() < 4 || &raw[..4] != MAGIC {
        return Err(err("not a TCZP file"));
    }
    let mut r = Reader::new(raw);
    r.pos = 4;
    let hlen = r.uv()? as usize;
    let head = parse_head(r.take(hlen)?)?;
    let (groups, cls) = class_table(&mut r, head.nint)?;
    let header_bytes = r.pos;
    let mut blocks = Vec::new();
    let mut start = 0usize;
    while !r.done() {
        let len = r.uv()? as usize;
        let block = r.take(len)?;
        let n = Reader::new(block).uv()? as usize;
        if n < 1 || n > head.block_rows || n > head.rows - start {
            return Err(err("row count mismatch"));
        }
        blocks.push((block, start, n));
        start += n;
    }
    if start != head.rows {
        return Err(err("row count mismatch"));
    }
    Ok(File { cls, groups, head, blocks, header_bytes })
}

/// The class count and the class of each internal channel.
pub fn class_table(r: &mut Reader, nint: usize) -> Result<(usize, Vec<usize>)> {
    let groups = r.uv()?;
    if groups < 1 || groups > MAX_CLASSES {
        return Err(err("invalid class count"));
    }
    let cls = (0..nint).map(|_| r.uv()).collect::<Result<Vec<_>>>()?;
    if cls.iter().any(|&g| g >= groups) {
        return Err(err("invalid class map"));
    }
    Ok((groups as usize, cls.into_iter().map(|g| g as usize).collect()))
}

/// Decode one block into `out[c]`; returns its payload bytes (separate and pooled).
fn decode_block(f: &File, block: &[u8], out: &mut [&mut [i64]], ctx: &mut Ctx, pred: &mut Vec<i64>) -> Result<usize> {
    let h = &f.head;
    let mut r = Reader::new(block);
    let rows = r.uv()? as usize;
    let mut recs = Vec::with_capacity(h.nint);
    let mut sizes = vec![0usize; f.groups];
    for &c in &h.order {
        let flags = r.byte()?;
        let grid = if (flags >> 6) & 1 == 1 { h.grids[c] } else { grid_pair(&mut r)? };
        if poolable(flags) {
            sizes[f.cls[c]] += 1;
        }
        recs.push((c, flags, grid));
    }
    let mut tags = vec![SEPARATE; f.groups];
    match r.byte()? {
        0 => {}
        1 => {
            for g in (0..f.groups).filter(|&g| sizes[g] >= 2) {
                tags[g] = r.byte()?;
                if ![SEPARATE, ZSTD, RICE, PCODEC].contains(&tags[g]) {
                    return Err(err("invalid pool tag"));
                }
            }
        }
        _ => return Err(err("invalid pool flag")),
    }
    let pooled = |c: usize, flags: u8| poolable(flags) && tags[f.cls[c]] != SEPARATE;
    let mut own: Vec<Option<&[u8]>> = vec![None; h.nint];
    let mut payload_bytes = 0;
    for &(c, flags, _) in &recs {
        if !pooled(c, flags) {
            let len = r.uv()? as usize;
            own[c] = Some(r.take(len)?);
            payload_bytes += len;
        }
    }
    let mut pools: Vec<Vec<i64>> = vec![Vec::new(); f.groups];
    let mut slot: Vec<Option<(usize, usize)>> = vec![None; h.nint];
    for g in 0..f.groups {
        if tags[g] == SEPARATE {
            continue;
        }
        let members: Vec<usize> = recs.iter().filter(|&&(c, fl, _)| f.cls[c] == g && pooled(c, fl)).map(|x| x.0).collect();
        let count = rows.checked_mul(members.len()).ok_or_else(|| err("pool too large"))?;
        let len = r.uv()? as usize;
        let payload = r.take(len)?;
        payload_bytes += len;
        pools[g].try_reserve_exact(count).map_err(|_| err("pool too large"))?;
        pools[g].resize(count, 0);
        ctx.decompress(tags[g], 0, payload, &mut pools[g])?;
        for (i, &c) in members.iter().enumerate() {
            slot[c] = Some((g, i * rows));
        }
    }
    if !r.done() {
        return Err(err("trailing bytes in block"));
    }
    for &(c, flags, (base, step)) in &recs {
        let (used, backend, order) = (flags >> 7, (flags >> 4) & 3, flags & 15);
        if order == FLOAT_VIEW {
            if backend != PCODEC || used == 1 || (base, step) != (0, 1) {
                return Err(err("invalid float channel"));
            }
            let mut v = vec![0f64; rows];
            tcz::backend::pco_into(own[c].ok_or_else(|| err("missing payload"))?, &mut v)?;
            for (o, x) in out[c].iter_mut().zip(v) {
                *o = x.to_bits() as i64;
            }
            continue;
        }
        if order > 2 {
            return Err(err("invalid delta order"));
        }
        match (own[c], slot[c]) {
            (Some(p), _) => ctx.decompress(backend, order, p, out[c])?,
            (None, Some((g, at))) => {
                out[c].copy_from_slice(&pools[g][at..at + rows]);
                undelta(out[c], order);
            }
            (None, None) => return Err(err("missing payload")),
        }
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
    Ok(payload_bytes)
}

fn decode_range(f: &File, range: std::ops::Range<usize>, mut chans: Vec<&mut [i64]>) -> Result<usize> {
    let mut ctx = Ctx::new()?;
    let mut pred = Vec::new();
    let first = f.blocks[range.start].1;
    let mut payload = 0;
    for &(block, start, n) in &f.blocks[range] {
        let mut parts: Vec<&mut [i64]> = chans.iter_mut().map(|c| &mut c[start - first..start - first + n]).collect();
        payload += decode_block(f, block, &mut parts, &mut ctx, &mut pred)?;
    }
    Ok(payload)
}

/// Columns and payload bytes of a TCZP or TCZP2 file; `threads` > 1 decodes ranges of blocks in parallel.
pub fn decode_with(raw: &[u8], threads: usize) -> Result<(Vec<Column>, usize)> {
    let f = if raw.starts_with(v2::MAGIC) { v2::parse(raw)? } else { parse(raw)? };
    decode_file(&f, threads)
}

/// Columns of the blocks `f` lists (all of a file, or one block on its own), in order.
pub fn decode_file(f: &File, threads: usize) -> Result<(Vec<Column>, usize)> {
    let h = &f.head;
    let total: usize = f.blocks.iter().map(|b| b.2).sum();
    let mut chans: Vec<Vec<i64>> = Vec::with_capacity(h.nint);
    for _ in 0..h.nint {
        let mut v = Vec::new();
        v.try_reserve_exact(total).map_err(|_| err("file too large for memory"))?;
        v.resize(total, 0);
        chans.push(v);
    }
    let nb = f.blocks.len();
    let mut payload = 0;
    if nb > 0 {
        let threads = threads.clamp(1, nb);
        let per = nb.div_ceil(threads);
        let ranges: Vec<std::ops::Range<usize>> = (0..nb).step_by(per).map(|s| s..(s + per).min(nb)).collect();
        let mut pieces: Vec<Vec<&mut [i64]>> = ranges.iter().map(|_| Vec::with_capacity(h.nint)).collect();
        for ch in chans.iter_mut() {
            let mut rest: &mut [i64] = ch.as_mut_slice();
            for (i, rg) in ranges.iter().enumerate() {
                let rows: usize = f.blocks[rg.clone()].iter().map(|b| b.2).sum();
                let (head, tail) = std::mem::take(&mut rest).split_at_mut(rows);
                pieces[i].push(head);
                rest = tail;
            }
        }
        payload = if ranges.len() == 1 {
            decode_range(f, ranges[0].clone(), pieces.pop().unwrap())?
        } else {
            let fr = f;
            std::thread::scope(|s| {
                let jobs: Vec<_> = ranges.iter().cloned().zip(pieces).map(|(rg, p)| s.spawn(move || decode_range(fr, rg, p))).collect();
                jobs.into_iter().map(|j| j.join().unwrap_or_else(|_| Err(err("decoder thread panicked")))).sum::<Result<usize>>()
            })?
        };
    }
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
    Ok((cols, payload))
}

pub fn decode(raw: &[u8]) -> Result<Vec<Column>> {
    Ok(decode_with(raw, 1)?.0)
}
