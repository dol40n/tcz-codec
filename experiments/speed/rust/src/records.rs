//! TCZ2 record sizes and checksums.

use crate::backend::Reader;
use crate::{err, parse, Result};

pub fn listing(raw: &[u8]) -> Result<String> {
    let h = parse(raw)?;
    let mut out = String::from("block\tch\tflags\trec_len\tpayload_len\tcrc32\n");
    let (mut bodies, mut prefixes) = (0usize, 0usize);
    let mut at = h.header_bytes;
    for (b, &(block, _, n)) in h.blocks.iter().enumerate() {
        let mut pre = Reader::new(&raw[at..]);
        let len = pre.uv()? as usize;
        if len != block.len() {
            return Err(err("block length prefix"));
        }
        prefixes += pre.pos;
        bodies += len;
        at += pre.pos + len;
        let mut r = Reader::new(block);
        if r.uv()? as usize != n {
            return Err(err("block row count"));
        }
        for &c in &h.order {
            let start = r.pos;
            let flags = r.byte()?;
            if (flags >> 6) & 1 == 0 {
                r.sv()?;
                r.uv()?;
            }
            let plen = r.uv()? as usize;
            r.take(plen)?;
            let rec = &block[start..r.pos];
            out.push_str(&format!("{b}\t{c}\t{flags}\t{}\t{plen}\t{:08x}\n", rec.len(), crc32fast::hash(rec)));
        }
        if !r.done() {
            return Err(err("trailing bytes in block"));
        }
    }
    if h.header_bytes + prefixes + bodies != raw.len() {
        return Err(err("file balance"));
    }
    let head = crc32fast::hash(&raw[..h.header_bytes]);
    Ok(format!("# header {} header_crc32 {head:08x} prefixes {prefixes} bodies {bodies} file {}\n{out}", h.header_bytes, raw.len()))
}
