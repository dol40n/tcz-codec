//! Cross-channel integer predictors; arithmetic mirrors numpy int64 (wrapping, floor division).

use crate::backend::Reader;
use crate::{err, Result};

pub const PROD: u8 = 1;
pub const RATIO: u8 = 2;
pub const HYPOT: u8 = 3;
pub const HYPOT_RATIO: u8 = 4;
pub const LINEAR: u8 = 5;
pub const PROD3: u8 = 6;

#[derive(Clone, Debug)]
pub struct Predictor {
    pub kind: u8,
    pub sources: Vec<usize>,
    pub weights: Vec<i64>,
    pub shift: i64,
    pub intercept: i64,
}

pub type Plan = Vec<Option<Predictor>>;

fn arity(kind: u8) -> Option<usize> {
    match kind {
        PROD | RATIO | HYPOT => Some(2),
        HYPOT_RATIO | PROD3 => Some(3),
        _ => None,
    }
}

#[inline]
pub fn floor_div(a: i64, b: i64) -> i64 {
    if b == 0 {
        return 0;
    }
    let q = a.wrapping_div(b);
    if a.wrapping_rem(b) != 0 && ((a < 0) != (b < 0)) { q.wrapping_sub(1) } else { q }
}

#[inline]
pub fn round_div(num: i64, den: i64) -> i64 {
    let (n, d) = if den < 0 { (num.wrapping_neg(), den.wrapping_neg()) } else { (num, den) };
    floor_div(n.wrapping_mul(2).wrapping_add(d), d.wrapping_mul(2))
}

#[inline]
fn isqrt(x: i64) -> i64 {
    if x <= 0 {
        return 0;
    }
    let mut r = (x as f64).sqrt() as i64;
    while r.wrapping_mul(r) > x {
        r -= 1;
    }
    while (r + 1).wrapping_mul(r + 1) <= x {
        r += 1;
    }
    r
}

/// Numerator and denominator of a nonlinear predictor at row `i`; the prediction is w * num / den.
#[inline]
pub fn features(kind: u8, src: &[&[i64]], i: usize) -> (i64, i64) {
    let a = src[0][i];
    let b = src[1][i];
    match kind {
        PROD => (a.wrapping_mul(b), 1),
        PROD3 => (a.wrapping_mul(b).wrapping_mul(src[2][i]), 1),
        RATIO => (a, b),
        HYPOT => (isqrt(a.wrapping_mul(a).wrapping_add(b.wrapping_mul(b))), 1),
        _ => (isqrt(a.wrapping_mul(a).wrapping_add(b.wrapping_mul(b))), src[2][i]),
    }
}

/// Prediction for `rows` values from already decoded source channels.
pub fn evaluate(p: &Predictor, src: &[&[i64]], out: &mut [i64]) {
    let up = (-p.shift).max(0) as u32;
    let down = 1i64.wrapping_shl(p.shift.max(0) as u32);
    if p.kind == LINEAR {
        out.fill(0);
        for (&w, col) in p.weights.iter().zip(src) {
            for (o, &c) in out.iter_mut().zip(col.iter()) {
                *o = o.wrapping_add(w.wrapping_mul(c));
            }
        }
        for o in out.iter_mut() {
            *o = round_div(o.wrapping_shl(up), down).wrapping_add(p.intercept);
        }
        return;
    }
    let w = p.weights[0];
    for (i, o) in out.iter_mut().enumerate() {
        let (num, den) = features(p.kind, src, i);
        let (num, den) = if den == 0 { (0, 1) } else { (num, den) };
        *o = round_div(num.wrapping_mul(w).wrapping_shl(up), den.wrapping_mul(down)).wrapping_add(p.intercept);
    }
}

fn creates_cycle(plan: &Plan, target: usize, sources: &[usize]) -> bool {
    let mut stack: Vec<usize> = sources.to_vec();
    let mut seen = vec![false; plan.len()];
    while let Some(s) = stack.pop() {
        if s == target {
            return true;
        }
        if seen[s] {
            continue;
        }
        seen[s] = true;
        if let Some(p) = &plan[s] {
            stack.extend_from_slice(&p.sources);
        }
    }
    false
}

pub fn read_plan(r: &mut Reader, nint: usize) -> Result<Plan> {
    let mut plan: Plan = vec![None; nint];
    let n = r.uv()?;
    for _ in 0..n {
        let target = r.uv()? as usize;
        let kind = r.byte()?;
        let ns = r.uv()? as usize;
        if ns > nint {
            return Err(err("invalid predictor plan"));
        }
        let sources = (0..ns).map(|_| r.uv().map(|v| v as usize)).collect::<Result<Vec<_>>>()?;
        let nw = r.uv()? as usize;
        if nw > nint.max(1) {
            return Err(err("invalid predictor plan"));
        }
        let weights = (0..nw).map(|_| r.sv()).collect::<Result<Vec<_>>>()?;
        let shapes_ok = arity(kind) == Some(sources.len()) && weights.len() == 1
            || kind == LINEAR && !weights.is_empty() && weights.len() == sources.len();
        let valid = target < nint && plan[target].is_none() && sources.iter().all(|&s| s < nint) && shapes_ok;
        if !valid || creates_cycle(&plan, target, &sources) {
            return Err(err("invalid predictor plan"));
        }
        let shift = r.sv()?;
        let intercept = r.sv()?;
        if !(-62..=62).contains(&shift) {
            return Err(err("invalid predictor shift"));
        }
        plan[target] = Some(Predictor { kind, sources, weights, shift, intercept });
    }
    Ok(plan)
}

pub fn write_plan(out: &mut Vec<u8>, plan: &Plan) {
    use crate::backend::{put_sv, put_uv};
    put_uv(out, plan.iter().filter(|p| p.is_some()).count() as u64);
    for (t, p) in plan.iter().enumerate() {
        let Some(p) = p else { continue };
        put_uv(out, t as u64);
        out.push(p.kind);
        put_uv(out, p.sources.len() as u64);
        for &s in &p.sources {
            put_uv(out, s as u64);
        }
        put_uv(out, p.weights.len() as u64);
        for &w in &p.weights {
            put_sv(out, w);
        }
        put_sv(out, p.shift);
        put_sv(out, p.intercept);
    }
}

/// Channels ordered so every predictor's sources come before its target.
pub fn decode_order(plan: &Plan) -> Vec<usize> {
    let n = plan.len();
    let mut order = Vec::with_capacity(n);
    let mut done = vec![false; n];
    for c in 0..n {
        let mut stack = vec![(c, 0usize)];
        while let Some((node, i)) = stack.pop() {
            if done[node] {
                continue;
            }
            let srcs = plan[node].as_ref().map(|p| p.sources.as_slice()).unwrap_or(&[]);
            if i < srcs.len() {
                stack.push((node, i + 1));
                if !done[srcs[i]] {
                    stack.push((srcs[i], 0));
                }
            } else {
                done[node] = true;
                order.push(node);
            }
        }
    }
    order
}
