//! EXACT-LADDER scale search.

use crate::encode::{choose_scale, scale, to_ints};
use crate::float::Column;
use std::cell::Cell;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::Instant;

static ENABLED: AtomicBool = AtomicBool::new(false);
const LIMIT: f64 = 4503599627370496.0;
const CS_WALL_NS: usize = 0;
const CS_CPU_NS: usize = 1;
const CALLS: usize = 2;
const HITS: usize = 3;
const MISSES: usize = 4;
const CHECKS_HIT: usize = 5;
const CHECKS_MISS: usize = 6;
const SCORES: usize = 7;
const NAMES: [&str; 8] = ["choose_scale_wall_ns", "choose_scale_cpu_ns", "ladder_calls", "ladder_hits", "ladder_misses", "ladder_checks_hit", "ladder_checks_miss", "scores"];
static C: [AtomicU64; 8] = [const { AtomicU64::new(0) }; 8];

thread_local! {
    static LAST: Cell<Option<Last>> = const { Cell::new(None) };
}

pub fn set(on: bool) {
    ENABLED.store(on, Ordering::Relaxed);
}

pub fn enabled() -> bool {
    ENABLED.load(Ordering::Relaxed)
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Last {
    pub sample: usize,
    pub scored: u64,
    pub ladder: Option<(Option<u8>, u64)>,
    pub old_early: Option<u8>,
    pub result: Option<(u8, u64)>,
}

impl Last {
    pub(crate) fn new(sample: usize) -> Self {
        Last { sample, ..Default::default() }
    }

    pub(crate) fn done(mut self, r: Option<(u8, u64)>) -> Option<(u8, u64)> {
        self.result = r;
        C[SCORES].fetch_add(self.scored, Ordering::Relaxed);
        LAST.with(|l| l.set(Some(self)));
        r
    }

    pub(crate) fn early(mut self, e: u8) -> Option<(u8, u64)> {
        self.old_early = Some(e);
        self.done(Some((e, 1)))
    }
}

pub(crate) fn try_first(sample: &[f64], big: f64, st: &mut Last) -> Option<u8> {
    if !enabled() {
        return None;
    }
    let (hit, checks) = exact_ladder(sample, big);
    st.ladder = Some((hit, checks));
    C[CALLS].fetch_add(1, Ordering::Relaxed);
    C[if hit.is_some() { HITS } else { MISSES }].fetch_add(1, Ordering::Relaxed);
    C[if hit.is_some() { CHECKS_HIT } else { CHECKS_MISS }].fetch_add(checks, Ordering::Relaxed);
    hit
}

pub fn exact_ladder(sample: &[f64], big: f64) -> (Option<u8>, u64) {
    let (mut pos, mut checks) = (0usize, 0u64);
    for e in 0..16u8 {
        let m = scale(e, 1);
        if big * m >= LIMIT {
            continue;
        }
        while pos < sample.len() {
            checks += 1;
            let v = sample[pos];
            let k = (v * m).round_ties_even() as i64;
            if (k as f64 / m).to_bits() != v.to_bits() {
                break;
            }
            pos += 1;
        }
        if pos == sample.len() {
            return (Some(e), checks);
        }
    }
    (None, checks)
}

pub(crate) fn timed<T>(f: impl FnOnce() -> T) -> T {
    let (u0, s0, _) = crate::counters::rusage();
    let t = Instant::now();
    let r = f();
    let w = t.elapsed().as_nanos() as u64;
    let (u1, s1, _) = crate::counters::rusage();
    C[CS_WALL_NS].fetch_add(w, Ordering::Relaxed);
    C[CS_CPU_NS].fetch_add(((u1 - u0 + s1 - s0) * 1e9).round() as u64, Ordering::Relaxed);
    r
}

pub fn json() -> String {
    let v: Vec<String> = NAMES.iter().zip(C.iter()).map(|(n, c)| format!("\"{n}\": {}", c.load(Ordering::Relaxed))).collect();
    format!("{{\"exact_ladder\": {}, {}}}", enabled(), v.join(", "))
}

fn take_last() -> Option<Last> {
    LAST.with(|l| l.take())
}

#[derive(Default)]
struct Tally {
    columns: usize,
    calls: usize,
    hits: usize,
    misses: usize,
    checks_hit: u64,
    checks_miss: u64,
    scores_a: u64,
    scores_b: u64,
    bad: Vec<String>,
    rows: Vec<String>,
}

impl Tally {
    fn column(&mut self, i: usize, col: &Column) {
        if matches!(col, Column::Int(_)) {
            return;
        }
        self.columns += 1;
        set(false);
        take_last();
        let a = to_ints(col, None);
        let la = take_last();
        set(true);
        let b = to_ints(col, None);
        let lb = take_last();
        set(false);
        let mut why = vec![];
        if a != b {
            why.push("mapping differs");
        }
        match (la, lb) {
            (None, None) => {}
            (Some(la), Some(lb)) => {
                self.calls += 1;
                self.scores_a += la.scored;
                self.scores_b += lb.scored;
                if la.result != lb.result || la.sample != lb.sample || la.ladder.is_some() || lb.old_early.is_some() {
                    why.push("scale or record differs");
                }
                match lb.ladder {
                    Some((Some(e), checks)) => {
                        self.hits += 1;
                        self.checks_hit += checks;
                        if la.old_early != Some(e) || checks != (lb.sample + e as usize) as u64 || lb.scored != 0 || lb.result != Some((e, 1)) {
                            why.push("hit does not match the stock early exit");
                        }
                    }
                    Some((None, checks)) => {
                        self.misses += 1;
                        self.checks_miss += checks;
                        if la.old_early.is_some() || checks > (lb.sample + 15) as u64 || lb.scored != la.scored {
                            why.push("miss does not match the stock search");
                        }
                    }
                    None => why.push("ladder did not run"),
                }
                let (e, d) = la.result.map_or((-1, 0), |(e, d)| (e as i32, d));
                let lad = lb.ladder.map_or((-1, 0), |(h, c)| (h.map_or(-1, |e| e as i32), c));
                self.rows.push(format!("[{i}, {e}, {d}, {}, {}, {}, {}, {}, {}]", a.0.kind, lb.sample, lad.0, lad.1, la.scored, lb.scored));
            }
            _ => why.push("choose_scale called in one run only"),
        }
        if !why.is_empty() {
            self.bad.push(format!("[{i}, \"{}\"]", why.join("; ")));
        }
    }

    fn json(&self, extra: &str) -> String {
        format!(
            "{{\"columns\": {}, \"choose_scale_calls\": {}, \"hits\": {}, \"misses\": {}, \"checks_hit\": {}, \"checks_miss\": {}, \"scores_stock\": {}, \"scores_ladder\": {}, \"failures\": [{}], {extra}\"row_fields\": [\"column\", \"e\", \"d\", \"kind\", \"sample\", \"ladder_e\", \"checks\", \"scores_stock\", \"scores_ladder\"],\n\"rows\": [\n{}\n]}}\n",
            self.columns, self.calls, self.hits, self.misses, self.checks_hit, self.checks_miss, self.scores_a, self.scores_b, self.bad.join(", "), self.rows.join(",\n")
        )
    }
}

pub fn scalecheck(cols: &[Column]) -> (String, bool) {
    let mut t = Tally::default();
    for (i, c) in cols.iter().enumerate() {
        t.column(i, c);
    }
    (t.json(""), t.bad.is_empty())
}

fn opt_e(e: Option<u8>) -> String {
    e.map_or("null".into(), |v| v.to_string())
}

fn opt_scale(r: Option<(u8, u64)>) -> String {
    r.map_or("null".into(), |(e, d)| format!("[{e}, {d}]"))
}

fn tie_case(out: &mut Vec<String>) -> bool {
    let x = 35184372088832.203125f64;
    let mut ok = x == 2f64.powi(45) + 13.0 / 64.0;
    let k10 = (x * 10.0).round_ties_even() as i64;
    ok &= k10 == 351843720888322 && (k10 as f64 / 10.0).to_bits() == x.to_bits();
    let p = x * 100.0;
    let k100 = p.round_ties_even() as i64;
    ok &= p == 3518437208883220.5 && k100 == 3518437208883220 && (k100 as f64 / 100.0).to_bits() == x.to_bits();
    for seq in [[x, 0.01], [0.01, x], [-x, 0.01], [0.01, -x]] {
        let big = seq.iter().fold(0f64, |a, &v| a.max(v.abs()));
        let (e, checks) = exact_ladder(&seq, big);
        set(false);
        let stock = choose_scale(&seq);
        set(true);
        let lad = choose_scale(&seq);
        set(false);
        let good = e == Some(2) && checks == 4 && stock == Some((2, 1)) && lad == Some((2, 1));
        out.push(format!("[[{:?}, {:?}], {}, {checks}, {}, {}, {good}]", seq[0], seq[1], opt_e(e), opt_scale(stock), opt_scale(lad)));
        ok &= good;
    }
    ok
}

pub fn selftest() -> (String, bool) {
    let mut cases = vec![];
    let ok_tie = tie_case(&mut cases);
    let cols = synthetic_columns();
    let mut t = Tally::default();
    for (i, c) in cols.into_iter().enumerate() {
        t.column(i, &Column::Float(c));
    }
    let ok = ok_tie && t.bad.is_empty();
    (t.json(&format!("\"tie_case_ok\": {ok_tie}, \"tie_case\": [{}], ", cases.join(", "))), ok)
}

pub fn synthetic_columns() -> Vec<Vec<f64>> {
    let mut seed = 0x5eed_u64;
    let mut rnd = move || {
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        seed >> 11
    };
    let pow = |e: u8| scale(e, 1);
    let last_sampled = |n: usize| {
        let step = (n / 4096).max(1);
        step * (4096.min((n - 1) / step + 1) - 1)
    };
    let mut cols: Vec<Vec<f64>> = vec![];
    for &n in &[1usize, 2, 255, 4095, 4096, 4097, 5000, 8191, 8192] {
        for e in 0..16u8 {
            let base: Vec<f64> = (0..n).map(|_| { let r = rnd(); let s = if r & 1 == 0 { 1.0 } else { -1.0 }; s * ((r >> 1) % 1_000_000) as f64 / pow(e) }).collect();
            cols.push(base.clone());
            let mut last = base.clone();
            let j = last_sampled(n);
            last[j] = f64::from_bits(last[j].to_bits() + 1);
            cols.push(last);
            let mut first = base.clone();
            first[0] = f64::from_bits(first[0].to_bits() + 1);
            cols.push(first);
            for big in [1e4, 1e11, 1e14, 4.5e15, 1e300] {
                if n > 4096 {
                    let mut c = base.clone();
                    let j = if n >= 8192 { 1 } else { n - 1 };
                    c[j] = big;
                    cols.push(c);
                }
            }
            let mixed: Vec<f64> = (0..n).map(|_| { let r = rnd(); ((r >> 5) % 1000) as f64 / pow((r % (e as u64 + 1)) as u8) }).collect();
            cols.push(mixed);
            let edge: Vec<f64> = (0..n.min(64)).map(|j| { let s = if j & 1 == 0 { 1.0 } else { -1.0 }; let q = (4503599627370496.0 - (j / 2) as f64 * 0.5) / pow(e); s * f64::from_bits((q.to_bits() as i64 + (j as i64 % 5) - 2) as u64) }).collect();
            cols.push(edge);
            let mut masked = base.clone();
            for (j, s) in [0x8000000000000000u64, 0x7FF0000000000000, 0xFFF0000000000000, 0x7FF8000000000000, 0xFFF8000000000000].iter().enumerate() {
                if j < n {
                    masked[(j * 7) % n] = f64::from_bits(*s);
                }
            }
            cols.push(masked);
        }
    }
    let x = 35184372088832.203125f64;
    cols.extend([vec![x, 0.01], vec![0.01, x], vec![-x, 0.01], vec![0.01, -x]]);
    for y in [1.0, 1e-15, f64::from_bits(1f64.to_bits() + 1), f64::from_bits(1)] {
        let mut c = vec![1.0; 4096];
        c[4095] = y;
        cols.push(c);
    }
    cols.push(vec![0.0; 300]);
    cols.push(vec![f64::from_bits(1), f64::MIN_POSITIVE, 0.0, 5e-324, 2.2e-308]);
    cols.push((0..4096).map(|_| loop { let v = f64::from_bits(rnd() << 11 | rnd() & 0x7ff); if v.is_finite() { break v; } }).collect());
    cols.push(vec![f64::from_bits(0x7FF8000000000001), 1.5, 2.5]);
    cols.push(vec![f64::NAN, f64::INFINITY, -0.0]);
    cols.push(vec![4503599627370495.5, 1.0]);
    cols.push(vec![-4503599627370495.5, 0.5, 0.25]);
    cols
}
