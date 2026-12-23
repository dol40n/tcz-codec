//! Call counters (relaxed increments, no per-call timers) and process resource usage.

use std::sync::atomic::{AtomicU64, Ordering};

pub const CHOOSE_SCALE: usize = 0;
pub const A0_PCO: usize = 1;
pub const CONST_STREAM: usize = 2;
pub const CONTEST: usize = 3;
pub const ZSTD0: usize = 4;
pub const RICE0: usize = 7;
pub const PCO_CONTEST: usize = 10;
pub const VIEW_PCO: usize = 11;
pub const VIEW_CHECK: usize = 12;
pub const VIEW_FALLBACK: usize = 13;
pub const TIME_PCO: usize = 14;
pub const TIME_CHECK: usize = 15;
pub const TIME_FALLBACK: usize = 16;
pub const PROBE_B: usize = 17;
pub const PROBE_REFINE: usize = 18;
pub const PAIR_CHECK: usize = 19;
pub const PAIR_FALLBACK: usize = 20;
pub const STOCK_RECORD: usize = 21;
const N: usize = 22;

pub const NAMES: [&str; N] = [
    "choose_scale_calls",
    "a0_pco_probe_calls",
    "const_streams",
    "full_contests",
    "zstd19_order0",
    "zstd19_order1",
    "zstd19_order2",
    "rice_order0",
    "rice_order1",
    "rice_order2",
    "pco_contest_calls",
    "pco_view_calls",
    "view_decode_checks",
    "view_fallbacks",
    "pco_time_calls",
    "time_decode_checks",
    "time_fallbacks",
    "pco_probe_b_calls",
    "pco_probe_refine_calls",
    "pair_reconstruction_checks",
    "pair_fallbacks",
    "stock_record_calls",
];

static COUNTS: [AtomicU64; N] = [const { AtomicU64::new(0) }; N];

#[inline]
pub fn bump(i: usize) {
    COUNTS[i].fetch_add(1, Ordering::Relaxed);
}

pub fn snapshot() -> Vec<(&'static str, u64)> {
    NAMES.iter().zip(COUNTS.iter()).map(|(n, c)| (*n, c.load(Ordering::Relaxed))).collect()
}

pub fn rusage() -> (f64, f64, i64) {
    let mut u: libc::rusage = unsafe { std::mem::zeroed() };
    unsafe { libc::getrusage(libc::RUSAGE_SELF, &mut u) };
    let t = |v: libc::timeval| v.tv_sec as f64 + v.tv_usec as f64 * 1e-6;
    (t(u.ru_utime), t(u.ru_stime), u.ru_maxrss as i64)
}
