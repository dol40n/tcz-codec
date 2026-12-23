//! Sensor step estimation from training observations.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub struct Model {
    pub p: u32,
    pub q: u32,
    pub offset: i32,
    pub digits: u32,
}
const POW: [u64; 19] = [
    1,
    10,
    100,
    1000,
    10000,
    100000,
    1000000,
    10000000,
    100000000,
    1000000000,
    10000000000,
    100000000000,
    1000000000000,
    10000000000000,
    100000000000000,
    1000000000000000,
    10000000000000000,
    100000000000000000,
    1000000000000000000,
];
fn quantize(x: f64) -> f64 {
    let z = x.abs();
    if !(0.0001..1e15).contains(&z) {
        return x;
    }
    let bits = z.to_bits();
    let exponent = ((bits >> 52) as i32) - 1023;
    let mut a = 14 - ((exponent * 1233) >> 12);
    a = a.clamp(0, 18);
    if a > 0 && z >= 1e15 / (POW[a as usize] as f64) {
        a -= 1;
    }
    let pow = POW[a as usize];
    let h = (52 - exponent) as u32;
    let prod = (((bits & ((1u64 << 52) - 1)) | (1u64 << 52)) as u128) * (pow as u128);
    let w = prod >> h;
    let rem = prod - (w << h);
    let mid = 1u128 << (h - 1);
    let k = w + u128::from(rem > mid || rem == mid && w & 1 == 1);
    (k as f64 / pow as f64).copysign(x)
}
impl Model {
    #[inline]
    pub fn y(self, k: i32) -> f64 {
        let x = (k as i64 * self.p as i64 + self.offset as i64) as f64 / (self.q as f64);
        if self.digits == 0 {
            x
        } else {
            quantize(x)
        }
    }
    #[inline]
    pub fn k(self, x: f64) -> i32 {
        ((x * self.q as f64 - self.offset as f64) / self.p as f64)
            .round_ties_even()
            .clamp(-1e9, 1e9) as i32
    }
    pub fn valid(self, x: f64) -> bool {
        self.y(self.k(x)).to_bits() == x.to_bits()
    }
}
fn fraction(x: f64) -> Option<(u32, u32)> {
    if !(1e-8..1e7).contains(&x) {
        return None;
    }
    let mut z = x;
    let (mut a, mut b, mut c, mut d) = (0u64, 1u64, 1u64, 0u64);
    for _ in 0..32 {
        let u = z.floor() as u64;
        if u > 1_000_000_000 {
            break;
        }
        let (e, f) = (u * c + a, u * d + b);
        if e > 1_000_000_000 || f > 1_000_000_000 {
            break;
        }
        if e != 0 && (x - e as f64 / f as f64).abs() < 1e-10 * x {
            return Some((e as u32, f as u32));
        }
        (a, b, c, d) = (c, d, e, f);
        z = 1. / (z - u as f64);
    }
    None
}
pub fn learn(train: &[f64]) -> Option<Model> {
    let mut v: Vec<_> = train.iter().copied().filter(|v| v.is_finite()).collect();
    v.sort_unstable_by(f64::total_cmp);
    v.dedup();
    if v.len() < 4 {
        return None;
    }
    let mut gaps: Vec<_> = v
        .windows(2)
        .map(|w| w[1] - w[0])
        .filter(|&x| x > 1e-10)
        .collect();
    if gaps.is_empty() {
        return None;
    }
    gaps.sort_unstable_by(f64::total_cmp);
    let mut tested = Vec::new();
    let mut best = None;
    let mut good = 0;
    for pct in [25, 5, 50, 90] {
        let gap = gaps[pct * gaps.len() / 100];
        let Some((p, q)) = fraction(gap) else {
            continue;
        };
        if tested.contains(&(p, q)) {
            continue;
        }
        tested.push((p, q));
        let x = v[v.len() / 2];
        let phase = (x * q as f64).rem_euclid(p as f64);
        let phase = if phase > (p as f64) * 0.5 {
            phase - p as f64
        } else {
            phase
        };
        for mul in [1, 2, 10] {
            if p > 1_000_000_000 / mul || q > 1_000_000_000 / mul {
                continue;
            }
            for digits in [0, 15] {
                let m = Model {
                    p: p * mul,
                    q: q * mul,
                    offset: (phase * mul as f64).round() as i32,
                    digits,
                };
                let count = train.iter().step_by(16).filter(|&&x| m.valid(x)).count();
                if count > good {
                    good = count;
                    best = Some(m)
                }
                if count == train.len() / 16 {
                    return best;
                }
            }
        }
    }
    best.filter(|_| good * 4 >= 3 * (train.len() / 16))
}
