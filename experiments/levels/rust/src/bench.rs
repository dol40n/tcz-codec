//! Performance measurements.

use crate::io::{read_tczd, Col};
use crate::lv01::{self, Mode};
use std::time::Instant;

pub fn cpu() -> f64 {
    let s = std::fs::read_to_string("/proc/self/stat").unwrap_or_default();
    let f: Vec<&str> = s.rsplit_once(')').map_or("", |x| x.1).split_whitespace().collect();
    let t = |i: usize| f.get(i).and_then(|v| v.parse::<f64>().ok()).unwrap_or(0.0);
    (t(11) + t(12)) / 100.0
}

pub fn hwm_kib() -> u64 {
    let s = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    s.lines().find(|l| l.starts_with("VmHWM:")).and_then(|l| l.split_whitespace().nth(1)).and_then(|v| v.parse().ok()).unwrap_or(0)
}

fn words(cols: &[Col]) -> Vec<Vec<u64>> {
    cols.iter().map(|c| match c {
        Col::Int(v) => v.iter().map(|&x| x as u64).collect(),
        Col::Float(v) => v.iter().map(|x| x.to_bits()).collect(),
    }).collect()
}

pub fn mode(name: &str) -> Option<Mode> {
    Some(match name {
        "direct" => Mode::Direct,
        "rule" => Mode::Rule,
        "rule_nof" => Mode::RuleNoF,
        "hindsight" => Mode::Hindsight,
        _ => return None,
    })
}

pub fn write(input: &[u8], out: &str, m: Mode, name: &str) -> String {
    let cols = read_tczd(input).expect("input");
    let (c0, t0) = (cpu(), Instant::now());
    let w = lv01::write(&cols, m);
    let (c1, wall) = (cpu(), t0.elapsed().as_secs_f64());
    std::fs::write(out, &w.bytes).expect("write");
    let count = |k: u8| w.modes.iter().filter(|&&x| x == k).count();
    format!(
        "{{\"op\":\"write\",\"mode\":\"{name}\",\"bytes\":{},\"header\":{},\"columns_direct\":{},\"columns_formula\":{},\"columns_dict\":{},\"cpu_s\":{:.2},\"wall_s\":{wall:.4},\"vmhwm_kib\":{}}}",
        w.bytes.len(), w.header, count(0), count(1), count(2), c1 - c0, hwm_kib())
}

struct Rng(u64);

impl Rng {
    fn below(&mut self, n: usize) -> usize {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 % n as u64) as usize
    }
}

fn pct(v: &mut [f64], p: f64) -> f64 {
    v.sort_by(f64::total_cmp);
    v[((v.len() - 1) as f64 * p).round() as usize]
}

pub fn read(file: &[u8], input_path: &str, all: bool, name: &str) -> (String, bool) {
    let (c0, t0) = (cpu(), Instant::now());
    let back = lv01::read_all(file);
    let (c1, wall) = (cpu(), t0.elapsed().as_secs_f64());
    let rss = hwm_kib();
    let h = lv01::header(file, usize::MAX).expect("header");
    let (ncols, nb) = (h.cols.len(), h.rows.div_ceil(crate::ceiling::BR));
    let mut r = Rng(1);
    let picks: Vec<(usize, usize)> = (0..2000).map(|_| (1 + r.below(ncols - 1), r.below(nb))).collect();
    let (mut times, mut need, mut got) = (Vec::new(), Vec::new(), Vec::new());
    let cq = cpu();
    for &(c, b) in &picks {
        let t = Instant::now();
        let q = lv01::query(file, c, b);
        times.push(t.elapsed().as_secs_f64() * 1e6);
        need.push(q.as_ref().map_or(0.0, |x| x.1 as f64));
        got.push(q.map(|x| x.0));
    }
    let qcpu = cpu() - cq;
    let input = words(&read_tczd(&std::fs::read(input_path).expect("input")).expect("input"));
    let br = crate::ceiling::BR;
    let block = |c: usize, b: usize| &input[c][b * br..((b + 1) * br).min(h.rows)];
    let mut exact = back.as_ref() == Some(&input);
    exact &= picks.iter().zip(&got).all(|(&(c, b), g)| g.as_deref() == Some(block(c, b)));
    let mut checked = picks.len();
    if all {
        for c in (0..ncols).rev() {
            for b in (0..nb).rev() {
                exact &= lv01::query(file, c, b).map(|x| x.0).as_deref() == Some(block(c, b));
                checked += 1;
            }
        }
    }
    let json = format!(
        "{{\"op\":\"read\",\"mode\":\"{name}\",\"bytes\":{},\"cpu_s\":{:.2},\"wall_s\":{wall:.4},\"vmhwm_after_decode_kib\":{rss},\"query_p50_us\":{:.2},\"query_p95_us\":{:.2},\"query_cpu_s\":{qcpu:.2},\"query_bytes_p50\":{},\"query_bytes_p95\":{},\"queries_checked\":{checked},\"exact\":{exact}}}",
        file.len(), c1 - c0, pct(&mut times, 0.5), pct(&mut times, 0.95), pct(&mut need, 0.5), pct(&mut need, 0.95));
    (json, exact)
}
