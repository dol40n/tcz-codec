//! Synthetic TCZD inputs for local tests.

use crate::io::Col;
use crate::model::Model;

pub const ROWS: usize = 8192 + 256 * 10 + 80;

struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }
    fn unit(&mut self) -> f64 {
        (self.next() >> 11) as f64 / (1u64 << 53) as f64
    }
}

pub fn columns() -> Vec<Col> {
    let mut r = Rng(0x9E37_79B9_7F4A_7C15);
    let level = Model { p: 500, q: 703, offset: 0, digits: 15 };
    let mut walk = 1000i32;
    let mut calibrated = Vec::with_capacity(ROWS);
    for _ in 0..ROWS {
        walk += (r.next() % 7) as i32 - 3;
        calibrated.push(level.y(walk));
    }
    let decimal: Vec<f64> = (0..ROWS).map(|i| ((i as f64 * 0.01).sin() * 2000.0).round() / 100.0).collect();
    let consts = [std::f64::consts::PI, std::f64::consts::E, 1.0 / 3.0, 2f64.sqrt(), 0.1, 7.25, -3.5];
    let dict: Vec<f64> = (0..ROWS).map(|_| consts[(r.next() % 7) as usize]).collect();
    let noise: Vec<f64> = (0..ROWS).map(|_| r.unit() * 1e3 - 500.0).collect();
    let mut specials = calibrated.clone();
    let marks = [
        (8192 + 3, f64::NAN),
        (8192 + 256 + 5, f64::from_bits(0x7FF8_0000_0000_0123)),
        (8192 + 512 + 7, f64::INFINITY),
        (8192 + 768 + 9, f64::NEG_INFINITY),
        (8192 + 1024 + 11, -0.0),
        (8192 + 1280 + 13, f64::from_bits(1)),
        (8192 + 1536 + 15, 1e300),
        (8192 + 1536 + 16, -1e-300),
        (100, f64::NAN),
        (5000, -0.0),
    ];
    for (i, v) in marks {
        specials[i] = v;
    }
    let mut rare: Vec<f64> = (0..ROWS).map(|_| [10.0, 20.0, 30.0][(r.next() % 3) as usize]).collect();
    for i in (8192..ROWS).step_by(97) {
        rare[i] = r.unit();
    }
    vec![
        Col::Int((0..ROWS as i64).map(|i| 1_600_000_000 + 60 * i).collect()),
        Col::Float(calibrated),
        Col::Float(decimal),
        Col::Float(dict),
        Col::Float(noise),
        Col::Float(specials),
        Col::Float(rare),
        Col::Float(vec![f64::NAN; ROWS]),
    ]
}
