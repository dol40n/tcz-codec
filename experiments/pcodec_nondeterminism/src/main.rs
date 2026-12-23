//! Repeatability check for pco's automatic mode choice.
//!   pmre VALUES.i64 [REPEATS]   little-endian i64 values from a file
//!   pmre synth:SEED[:MODEL] [REPEATS]   1024 synthetic values round(j * 1e16 / 199), j in 7..=32 from xorshift64:
//!                                       model 0 a bounded random walk, model 1 independent draws from a fixed histogram
//! Prints the compressed size, its SHA-256 prefix and the chunk mode and delta encoding, once per repeat.
use pco::standalone::{simple_compress, simple_decompress, DecompressorItem, FileDecompressor};
use pco::ChunkConfig;
use sha2::{Digest, Sha256};

fn synthetic(seed: u64, model: u32) -> Vec<i64> {
    // j-frequencies 7..=32 of a smooth, right-skewed load profile
    const W: [u64; 26] = [1, 3, 11, 66, 136, 117, 98, 65, 78, 71, 70, 48, 41, 44, 38, 24, 33, 25, 21, 16, 5, 6, 5, 1, 0, 1];
    let total: u64 = W.iter().sum();
    let mut x = seed.max(1);
    let mut next = move || {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        x
    };
    let mut j = 15i64;
    (0..1024)
        .map(|_| {
            j = match model {
                0 => (j + (next() % 5) as i64 - 2).clamp(7, 32),
                _ => {
                    let mut r = next() % total;
                    let mut k = 0;
                    while r >= W[k] {
                        r -= W[k];
                        k += 1;
                    }
                    7 + k as i64
                }
            };
            (j as f64 * 1e16 / 199.0).round() as i64
        })
        .collect()
}

fn main() {
    let src = std::env::args().nth(1).expect("usage: pmre VALUES.i64|synth:SEED [repeats]");
    let repeats: usize = std::env::args().nth(2).map_or(1, |r| r.parse().unwrap());
    let nums: Vec<i64> = match src.strip_prefix("synth:") {
        Some(spec) => {
            let (seed, model) = spec.split_once(':').unwrap_or((spec, "0"));
            synthetic(seed.parse().unwrap(), model.parse().unwrap())
        }
        None => std::fs::read(&src).unwrap().chunks_exact(8).map(|c| i64::from_le_bytes(c.try_into().unwrap())).collect(),
    };
    let input: Vec<u8> = nums.iter().flat_map(|v| v.to_le_bytes()).collect();
    println!("input sha256 {}", &format!("{:x}", Sha256::digest(&input))[..12]);
    for _ in 0..repeats {
        let out = simple_compress(&nums, &ChunkConfig::default()).unwrap();
        let (fd, rest) = FileDecompressor::new(out.as_slice()).unwrap();
        let DecompressorItem::Chunk(cd) = fd.chunk_decompressor::<i64, _>(rest).unwrap() else { panic!("no chunk") };
        let m = cd.meta();
        assert_eq!(simple_decompress::<i64>(&out).unwrap(), nums);
        println!("{} {} mode={:?} delta={:?}", out.len(), &format!("{:x}", Sha256::digest(&out))[..12], m.mode, m.delta_encoding);
    }
}
