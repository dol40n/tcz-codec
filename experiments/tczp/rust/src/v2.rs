//! TCZP2: the TCZP container with integrity checks. Port of `experiments/tczp/container.py`, the reference.
//!
//! Layout (fixed-width integers little-endian): b"TZP2", options byte (bit 0: block checksums, other bits 0),
//! uv(len h), h = TCZ2 header without checksum, uv(G), uv class per internal channel, u32 FileID = CRC32 of all
//! block bodies in order, u32 HeaderCRC = CRC32 of every byte before it; then exactly ceil(rows / block_rows) blocks, each uv(len) + body [+ u32 BlockCRC], with
//! BlockCRC = CRC32(u32 HeaderCRC || u64 index || u64 len || body) and the body a TCZP block body holding
//! min(block_rows, rows - index * block_rows) rows. Nothing may follow the last block.

use crate::{class_table, parse_head, File, Head};
use tcz::backend::{put_uv, Reader};
use tcz::float::Column;
use tcz::{err, Result};

pub const MAGIC: &[u8; 4] = b"TZP2";
pub const BLOCK_CRC: u8 = 1;

pub fn crc32(parts: &[&[u8]]) -> u32 {
    let mut h = crc32fast::Hasher::new();
    for p in parts {
        h.update(p);
    }
    h.finalize()
}

pub fn block_crc(header_crc: u32, index: u64, body: &[u8]) -> u32 {
    crc32(&[&header_crc.to_le_bytes(), &index.to_le_bytes(), &(body.len() as u64).to_le_bytes(), body])
}

fn u32_at(r: &mut Reader) -> Result<u32> {
    Ok(u32::from_le_bytes(r.take(4)?.try_into().unwrap()))
}

pub struct Header {
    pub head: Head,
    pub groups: usize,
    pub cls: Vec<usize>,
    pub crc: u32,
    pub checked: bool,
    /// Where the first block starts.
    pub end: usize,
}

pub fn blocks_in(h: &Head) -> usize {
    h.rows.div_ceil(h.block_rows)
}

pub fn rows_in(h: &Head, index: usize) -> usize {
    let n = blocks_in(h);
    if index + 1 < n { h.block_rows } else { h.rows - (n - 1) * h.block_rows }
}

pub fn parse_header(raw: &[u8]) -> Result<Header> {
    if raw.len() < 4 || &raw[..4] != MAGIC {
        return Err(err("not a TCZP2 file"));
    }
    if raw.len() < 5 || raw[4] & !BLOCK_CRC != 0 {
        return Err(err("invalid options"));
    }
    let mut r = Reader::new(raw);
    r.pos = 5;
    let hlen = r.uv()? as usize;
    let head = parse_head(r.take(hlen)?)?;
    let (groups, cls) = class_table(&mut r, head.nint)?;
    u32_at(&mut r)?;
    let at = r.pos;
    let crc = u32_at(&mut r)?;
    if crc != crc32(&[&raw[..at]]) {
        return Err(err("header checksum mismatch"));
    }
    Ok(Header { head, groups, cls, crc, checked: raw[4] & BLOCK_CRC != 0, end: r.pos })
}

/// The body of block `index` from its bytes (length, body, checksum), every check applied.
fn take_block<'a>(h: &Header, r: &mut Reader<'a>, index: usize) -> Result<&'a [u8]> {
    let len = r.uv()? as usize;
    let body = r.take(len)?;
    if h.checked && u32_at(r)? != block_crc(h.crc, index as u64, body) {
        return Err(err("block checksum mismatch"));
    }
    if Reader::new(body).uv()? != rows_in(&h.head, index) as u64 {
        return Err(err("row count mismatch"));
    }
    Ok(body)
}

pub fn parse(raw: &[u8]) -> Result<File<'_>> {
    let h = parse_header(raw)?;
    let mut r = Reader::new(raw);
    r.pos = h.end;
    let mut blocks = Vec::new();
    let mut start = 0;
    for i in 0..blocks_in(&h.head) {
        if r.done() {
            return Err(err("missing blocks"));
        }
        let body = take_block(&h, &mut r, i)?;
        let n = rows_in(&h.head, i);
        blocks.push((body, start, n));
        start += n;
    }
    if !r.done() {
        return Err(err("trailing bytes after the last block"));
    }
    Ok(File { head: h.head, cls: h.cls, groups: h.groups, blocks, header_bytes: h.end })
}

/// TCZP2 bytes for a TCZP file; the blocks are copied unchanged.
pub fn wrap(v1: &[u8], checksums: bool) -> Result<Vec<u8>> {
    let f = crate::parse(v1)?;
    let mut r = Reader::new(v1);
    r.pos = 4;
    let hlen = r.uv()? as usize;
    let tcz2_head = r.take(hlen)?;
    let mut out = MAGIC.to_vec();
    out.push(if checksums { BLOCK_CRC } else { 0 });
    put_uv(&mut out, hlen as u64);
    out.extend_from_slice(tcz2_head);
    out.extend_from_slice(&v1[r.pos..f.header_bytes]);
    let mut id = crc32fast::Hasher::new();
    for &(body, _, _) in &f.blocks {
        id.update(body);
    }
    out.extend_from_slice(&id.finalize().to_le_bytes());
    let crc = crc32(&[&out]);
    out.extend_from_slice(&crc.to_le_bytes());
    for (i, &(body, _, _)) in f.blocks.iter().enumerate() {
        put_uv(&mut out, body.len() as u64);
        out.extend_from_slice(body);
        if checksums {
            out.extend_from_slice(&block_crc(crc, i as u64, body).to_le_bytes());
        }
    }
    Ok(out)
}

/// Header length and the byte range of each block (length, body and checksum), for reading blocks one by one.
pub fn locate(raw: &[u8]) -> Result<(usize, Vec<std::ops::Range<usize>>)> {
    let h = parse_header(raw)?;
    let mut r = Reader::new(raw);
    r.pos = h.end;
    let mut out = Vec::new();
    while !r.done() {
        let at = r.pos;
        let len = r.uv()? as usize;
        r.take(len)?;
        if h.checked {
            r.take(4)?;
        }
        out.push(at..r.pos);
    }
    Ok((h.end, out))
}

/// One block from the header bytes, its position and its own bytes only; earlier blocks are never read.
pub fn decode_block(header: &[u8], index: usize, block: &[u8]) -> Result<Vec<Column>> {
    let h = parse_header(header)?;
    if h.end != header.len() {
        return Err(err("trailing bytes after the header"));
    }
    if index >= blocks_in(&h.head) {
        return Err(err("block index out of range"));
    }
    let mut r = Reader::new(block);
    let body = take_block(&h, &mut r, index)?;
    if !r.done() {
        return Err(err("trailing bytes after the block"));
    }
    let n = rows_in(&h.head, index);
    let f = File { head: h.head, cls: h.cls, groups: h.groups, blocks: vec![(body, 0, n)], header_bytes: h.end };
    Ok(crate::decode_file(&f, 1)?.0)
}
