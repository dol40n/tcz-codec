//! SCORE-BOUND scale search.

use crate::encode::to_ints;
use crate::float::Column;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};

static ENABLED: AtomicBool = AtomicBool::new(false);
static FULL: AtomicU64 = AtomicU64::new(0);
static SKIPPED: AtomicU64 = AtomicU64::new(0);
static VERIFY: AtomicBool = AtomicBool::new(false);
static VIOLATIONS: AtomicU64 = AtomicU64::new(0);

pub fn set(on: bool) {
    ENABLED.store(on, Ordering::Relaxed);
}

#[inline]
pub(crate) fn score(cost_k: f64, best: Option<f64>, cost_corr: impl FnOnce() -> f64) -> f64 {
    if ENABLED.load(Ordering::Relaxed) {
        if let Some(b) = best {
            if !(cost_k < b - 1e-9) {
                SKIPPED.fetch_add(1, Ordering::Relaxed);
                if VERIFY.load(Ordering::Relaxed) && cost_k + cost_corr() < b - 1e-9 {
                    VIOLATIONS.fetch_add(1, Ordering::Relaxed);
                }
                return f64::INFINITY;
            }
        }
    }
    FULL.fetch_add(1, Ordering::Relaxed);
    cost_k + cost_corr()
}

pub fn json() -> String {
    format!(
        "{{\"score_bound\": {}, \"scores_full\": {}, \"scores_skipped\": {}}}",
        ENABLED.load(Ordering::Relaxed),
        FULL.load(Ordering::Relaxed),
        SKIPPED.load(Ordering::Relaxed)
    )
}

fn counts() -> (u64, u64) {
    (FULL.load(Ordering::Relaxed), SKIPPED.load(Ordering::Relaxed))
}

fn search_columns() -> Vec<Vec<f64>> {
    let mut seed = 0xb0_u64;
    let mut rnd = move || {
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        seed >> 11
    };
    let mut cols = vec![];
    for &n in &[7usize, 256, 4096, 6000] {
        for &q in &[3.0f64, 7.0, 6.0, 9.0, 12.0, 64.0, 60.0, 36.0] {
            for &m in &[1.0f64, 0.1, 0.001, 1e-6, 1e3] {
                let c: Vec<f64> = (0..n).map(|_| ((rnd() % 200_001) as f64 - 100_000.0) / q * m).collect();
                cols.push(c.clone());
                let mut p = c;
                for j in (0..n).step_by(97) {
                    p[j] = f64::from_bits(p[j].to_bits() ^ (rnd() & 3));
                }
                cols.push(p);
            }
        }
    }
    cols
}

fn check(cols: &[Column]) -> (String, bool) {
    VERIFY.store(true, Ordering::Relaxed);
    let (mut floats, mut bad, mut rows) = (0usize, vec![], vec![]);
    let mut tot = [0u64; 3];
    for (i, col) in cols.iter().enumerate() {
        if matches!(col, Column::Int(_)) {
            continue;
        }
        floats += 1;
        set(false);
        let f0 = counts();
        let a = to_ints(col, None);
        let f1 = counts();
        set(true);
        let b = to_ints(col, None);
        let f2 = counts();
        set(false);
        if a != b {
            bad.push(i.to_string());
        }
        let (off, on_full, on_skip) = (f1.0 - f0.0, f2.0 - f1.0, f2.1 - f1.1);
        if f1.1 != f0.1 || on_full + on_skip != off {
            bad.push(format!("\"{i}: counts\""));
        }
        if off > 0 {
            rows.push(format!("[{i}, {}, {off}, {on_full}, {on_skip}]", a.0.kind));
            tot[0] += off;
            tot[1] += on_full;
            tot[2] += on_skip;
        }
    }
    VERIFY.store(false, Ordering::Relaxed);
    let violations = VIOLATIONS.swap(0, Ordering::Relaxed);
    if violations > 0 {
        bad.push(format!("\"{violations} skipped scales would have won\""));
    }
    let json = format!(
        "{{\"violations\": {violations}, \"float_columns\": {floats}, \"searched_columns\": {}, \"scores_off\": {}, \"scores_full_on\": {}, \"scores_skipped_on\": {}, \"failures\": [{}], \"row_fields\": [\"column\", \"kind\", \"scores_off\", \"full_on\", \"skipped_on\"],\n\"rows\": [\n{}\n]}}\n",
        rows.len(), tot[0], tot[1], tot[2], bad.join(", "), rows.join(",\n")
    );
    (json, bad.is_empty())
}

pub fn boundcheck(cols: Option<&[Column]>) -> (String, bool) {
    match cols {
        Some(c) => check(c),
        None => {
            let mut all: Vec<Column> = crate::ladder::synthetic_columns().into_iter().map(Column::Float).collect();
            all.extend(search_columns().into_iter().map(Column::Float));
            check(&all)
        }
    }
}
