//! Varints, ZigZag, Rice and the per-stream backends of the TCZ2 format.

use crate::{err, Result};

pub const CONST: u8 = 0;
pub const ZSTD: u8 = 1;
pub const PCODEC: u8 = 2;
pub const RICE: u8 = 3;
pub const RICE_CHUNK: usize = 64;
pub const RICE_ESC: u64 = 24;

#[inline]
pub fn zigzag(v: i64) -> u64 {
    ((v << 1) ^ (v >> 63)) as u64
}

#[inline]
pub fn unzigzag(z: u64) -> i64 {
    ((z >> 1) as i64) ^ -((z & 1) as i64)
}

pub fn put_uv(out: &mut Vec<u8>, mut n: u64) {
    while n >= 128 {
        out.push((n as u8 & 127) | 128);
        n >>= 7;
    }
    out.push(n as u8);
}

pub fn put_sv(out: &mut Vec<u8>, n: i64) {
    put_uv(out, zigzag(n));
}

pub struct Reader<'a> {
    pub raw: &'a [u8],
    pub pos: usize,
}

impl<'a> Reader<'a> {
    pub fn new(raw: &'a [u8]) -> Self {
        Reader { raw, pos: 0 }
    }

    #[inline]
    pub fn uv(&mut self) -> Result<u64> {
        let mut n: u64 = 0;
        let mut shift = 0u32;
        loop {
            let b = *self.raw.get(self.pos).ok_or_else(|| err("truncated varint"))?;
            self.pos += 1;
            if shift == 63 && b > 1 || shift > 63 {
                return Err(err("varint too long"));
            }
            n |= ((b & 127) as u64) << shift;
            if b & 128 == 0 {
                return Ok(n);
            }
            shift += 7;
        }
    }

    pub fn sv(&mut self) -> Result<i64> {
        Ok(unzigzag(self.uv()?))
    }

    pub fn take(&mut self, size: usize) -> Result<&'a [u8]> {
        let end = self.pos.checked_add(size).filter(|&e| e <= self.raw.len());
        let end = end.ok_or_else(|| err("truncated payload"))?;
        let chunk = &self.raw[self.pos..end];
        self.pos = end;
        Ok(chunk)
    }

    pub fn byte(&mut self) -> Result<u8> {
        Ok(self.take(1)?[0])
    }

    pub fn done(&self) -> bool {
        self.pos >= self.raw.len()
    }
}

pub fn delta(values: &[i64], order: u8) -> Vec<i64> {
    let mut v = values.to_vec();
    for _ in 0..order {
        for i in (1..v.len()).rev() {
            v[i] = v[i].wrapping_sub(v[i - 1]);
        }
    }
    v
}

pub fn undelta(v: &mut [i64], order: u8) {
    for _ in 0..order {
        let mut acc = 0i64;
        for x in v.iter_mut() {
            acc = acc.wrapping_add(*x);
            *x = acc;
        }
    }
}

pub fn varints(values: &[i64]) -> Vec<u8> {
    let mut out = Vec::with_capacity(values.len() * 2);
    for &v in values {
        put_uv(&mut out, zigzag(v));
    }
    out
}

fn unvarints(raw: &[u8], out: &mut [i64]) -> Result<()> {
    let mut r = Reader::new(raw);
    for x in out.iter_mut() {
        *x = unzigzag(r.uv()?);
    }
    if !r.done() {
        return Err(err("trailing bytes in varint stream"));
    }
    Ok(())
}

struct BitReader<'a> {
    data: &'a [u8],
    pos: usize,
}

impl BitReader<'_> {
    #[inline]
    fn peek64(&self) -> u64 {
        let byte = self.pos >> 3;
        let mut buf = [0u8; 9];
        let avail = self.data.len().saturating_sub(byte).min(9);
        buf[..avail].copy_from_slice(&self.data[byte..byte + avail]);
        let hi = u64::from_be_bytes(buf[..8].try_into().unwrap());
        let sh = (self.pos & 7) as u32;
        if sh == 0 { hi } else { (hi << sh) | (buf[8] as u64 >> (8 - sh)) }
    }

    #[inline]
    fn read(&mut self, width: u32) -> u64 {
        if width == 0 {
            return 0;
        }
        let v = self.peek64() >> (64 - width);
        self.pos += width as usize;
        v
    }
}

fn rice_decode(raw: &[u8], out: &mut [i64]) -> Result<()> {
    let count = out.len();
    let mut r = Reader::new(raw);
    let n_unary = r.uv()? as usize;
    let data = &raw[r.pos..];
    let total = data.len() * 8;
    let chunks = count.div_ceil(RICE_CHUNK);
    let u0 = 6 * chunks;
    let r0 = u0.checked_add(n_unary).filter(|&e| e <= total).ok_or_else(|| err("corrupt Rice stream"))?;
    let mut head = BitReader { data, pos: 0 };
    let mut unary = BitReader { data, pos: u0 };
    let mut rem = BitReader { data, pos: r0 };
    let mut k = 0u32;
    for (i, x) in out.iter_mut().enumerate() {
        if i % RICE_CHUNK == 0 {
            k = head.read(6) as u32;
        }
        let mut q = 0u64;
        loop {
            if unary.pos >= r0 {
                return Err(err("corrupt Rice stream"));
            }
            let ones = unary.peek64().leading_ones().min((r0 - unary.pos) as u32);
            q += ones as u64;
            unary.pos += ones as usize;
            if ones < 64 {
                break;
            }
        }
        if unary.pos >= r0 {
            return Err(err("corrupt Rice stream"));
        }
        unary.pos += 1;
        let width = if q >= RICE_ESC { 64 } else { k };
        if rem.pos + width as usize > total {
            return Err(err("truncated Rice remainder"));
        }
        let low = rem.read(width);
        let z = if q >= RICE_ESC { low } else { (q << k) | low };
        *x = unzigzag(z);
    }
    if unary.pos != r0 {
        return Err(err("corrupt Rice stream"));
    }
    Ok(())
}

pub fn rice_encode(values: &[i64]) -> Vec<u8> {
    let z: Vec<u64> = values.iter().map(|&v| zigzag(v)).collect();
    let mut ks = Vec::with_capacity(z.len().div_ceil(RICE_CHUNK));
    for c in z.chunks(RICE_CHUNK) {
        let mean = c.iter().map(|&x| x as f64).sum::<f64>() / c.len() as f64;
        let k0 = mean.max(1.0).log2().floor() as i64;
        let bits = |k: u32| -> u64 {
            c.iter().map(|&x| {
                let q = x >> k;
                if q >= RICE_ESC { RICE_ESC + 1 + 64 } else { q + 1 + k as u64 }
            }).sum()
        };
        let lo = (k0 - 2).max(0) as u32;
        let hi = (k0 + 3).min(63) as u32;
        ks.push((lo..hi).min_by_key(|&k| (bits(k), k)).unwrap_or(0));
    }
    let escape = |x: u64, k: u32| x >> k >= RICE_ESC;
    let n_unary: usize = z.iter().enumerate().map(|(i, &x)| {
        let k = ks[i / RICE_CHUNK];
        if escape(x, k) { RICE_ESC as usize + 1 } else { (x >> k) as usize + 1 }
    }).sum();
    let mut out = Vec::new();
    put_uv(&mut out, n_unary as u64);
    let mut w = BitWriter { bytes: out, acc: 0, nacc: 0 };
    for &k in &ks {
        w.write(k as u64, 6);
    }
    for (i, &x) in z.iter().enumerate() {
        let k = ks[i / RICE_CHUNK];
        let qc = if escape(x, k) { RICE_ESC as u32 } else { (x >> k) as u32 };
        w.write((1u64 << (qc + 1)) - 2, qc + 1);
    }
    for (i, &x) in z.iter().enumerate() {
        let k = ks[i / RICE_CHUNK];
        if escape(x, k) {
            w.write(x, 64);
        } else {
            w.write(x & ((1u64 << k) - 1), k);
        }
    }
    w.finish()
}

/// MSB-first bit packer; the last byte is padded with zero bits.
struct BitWriter {
    bytes: Vec<u8>,
    acc: u64,
    nacc: u32,
}

impl BitWriter {
    #[inline]
    fn write(&mut self, v: u64, width: u32) {
        if width > 32 {
            self.write(v >> 32, width - 32);
            self.write(v & 0xffff_ffff, 32);
            return;
        }
        if width == 0 {
            return;
        }
        self.acc = self.acc << width | (v & ((1u64 << width) - 1));
        self.nacc += width;
        while self.nacc >= 8 {
            self.nacc -= 8;
            self.bytes.push((self.acc >> self.nacc) as u8);
        }
        self.acc &= (1u64 << self.nacc) - 1;
    }

    fn finish(mut self) -> Vec<u8> {
        if self.nacc > 0 {
            self.bytes.push((self.acc << (8 - self.nacc)) as u8);
        }
        self.bytes
    }
}

pub struct Ctx {
    zstd: zstd::bulk::Decompressor<'static>,
    buf: Vec<u8>,
}

impl Ctx {
    pub fn new() -> Result<Self> {
        let zstd = zstd::bulk::Decompressor::new().map_err(|e| err(&format!("zstd: {e}")))?;
        Ok(Ctx { zstd, buf: Vec::new() })
    }

    /// Decode one stream of `out.len()` values in place.
    pub fn decompress(&mut self, backend: u8, order: u8, payload: &[u8], out: &mut [i64]) -> Result<()> {
        match backend {
            CONST => out.fill(0),
            ZSTD => {
                self.buf.clear();
                self.buf.reserve(out.len() * 10);
                self.zstd
                    .decompress_to_buffer(payload, &mut self.buf)
                    .map_err(|e| err(&format!("zstd: {e}")))?;
                unvarints(&self.buf, out)?;
            }
            RICE => rice_decode(payload, out)?,
            PCODEC => pco_into(payload, out)?,
            _ => return Err(err("unknown backend")),
        }
        undelta(out, order);
        Ok(())
    }
}

pub fn pco_into<T: pco::data_types::Number>(payload: &[u8], out: &mut [T]) -> Result<()> {
    let v: Vec<T> = pco::standalone::simple_decompress(payload).map_err(|e| err(&format!("pcodec: {e}")))?;
    if v.len() != out.len() {
        return Err(err("wrong pcodec length"));
    }
    out.copy_from_slice(&v);
    Ok(())
}
