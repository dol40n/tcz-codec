//! Block code packing.

fn width(x: u32) -> u8 {
    (32 - x.leading_zeros()) as u8
}

fn zz(x: i32) -> u32 {
    ((x << 1) ^ (x >> 31)) as u32
}

pub fn pack(a: &[i32], buf: &mut Vec<u8>) {
    let (mut lo, mut hi) = (a[0], a[0]);
    let (mut z, mut prev) = (0u32, a[0]);
    for &v in a {
        lo = lo.min(v);
        hi = hi.max(v);
        z |= zz(v.wrapping_sub(prev));
        prev = v;
    }
    let mut w = width((hi as i64 - lo as i64) as u32);
    let delta = width(z) < w;
    if delta {
        lo = a[0];
        w = width(z);
    }
    buf.push(w | ((delta as u8) << 7));
    buf.extend(lo.to_le_bytes());
    let (mut b, mut n) = (0u64, 0u32);
    prev = lo;
    for &v in a {
        let x = if delta { zz(v.wrapping_sub(prev)) } else { v.wrapping_sub(lo) as u32 };
        prev = v;
        b |= (x as u64) << n;
        n += w as u32;
        while n >= 8 {
            buf.push(b as u8);
            b >>= 8;
            n -= 8;
        }
    }
    if n > 0 {
        buf.push(b as u8);
    }
}

pub fn unpack(buf: &[u8], len: usize) -> Option<Vec<i32>> {
    let w = (*buf.first()? & 127) as u32;
    let delta = buf[0] >= 128;
    let lo = i32::from_le_bytes(buf.get(1..5)?.try_into().ok()?);
    let mask = if w == 32 { u32::MAX as u64 } else { (1u64 << w) - 1 };
    let mut out = Vec::with_capacity(len);
    let (mut b, mut n, mut pos, mut prev) = (0u64, 0u32, 5usize, lo);
    for _ in 0..len {
        while n < w {
            b |= (*buf.get(pos)? as u64) << n;
            pos += 1;
            n += 8;
        }
        let x = (b & mask) as u32;
        b >>= w;
        n -= w;
        let v = if delta { prev.wrapping_add(((x >> 1) as i32) ^ -((x & 1) as i32)) } else { lo.wrapping_add(x as i32) };
        out.push(v);
        prev = v;
    }
    (pos == buf.len()).then_some(out)
}
