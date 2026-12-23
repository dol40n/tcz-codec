//! Command line for the experimental TCZP container. Column files are the TCZD files of the `tcz` tool.

use std::time::Instant;
use tcz::encode::{encode, Options};
use tcz::float::{to_bits_column, Column};

fn cpu_seconds() -> f64 {
    let mut u: libc::rusage = unsafe { std::mem::zeroed() };
    unsafe { libc::getrusage(libc::RUSAGE_SELF, &mut u) };
    let t = |v: libc::timeval| v.tv_sec as f64 + v.tv_usec as f64 * 1e-6;
    t(u.ru_utime) + t(u.ru_stime)
}

fn peak_rss_bytes() -> u64 {
    let mut u: libc::rusage = unsafe { std::mem::zeroed() };
    unsafe { libc::getrusage(libc::RUSAGE_SELF, &mut u) };
    if cfg!(target_os = "macos") { u.ru_maxrss as u64 } else { u.ru_maxrss as u64 * 1024 }
}

fn read_plain(raw: &[u8]) -> Result<Vec<Column>, String> {
    if raw.len() < 16 || &raw[..4] != b"TCZD" {
        return Err("not a TCZD column file".into());
    }
    let ncols = u32::from_le_bytes(raw[4..8].try_into().unwrap()) as usize;
    let rows = u64::from_le_bytes(raw[8..16].try_into().unwrap()) as usize;
    let need = ncols.checked_mul(rows).and_then(|n| n.checked_mul(8)).and_then(|n| n.checked_add(16 + ncols));
    if need != Some(raw.len()) {
        return Err("TCZD size does not match its header".into());
    }
    let mut at = 16 + ncols;
    let mut cols = Vec::with_capacity(ncols);
    for &k in &raw[16..16 + ncols] {
        let words = raw[at..at + rows * 8].chunks_exact(8).map(|w| u64::from_le_bytes(w.try_into().unwrap()));
        cols.push(match k {
            0 => Column::Int(words.map(|w| w as i64).collect()),
            1 => Column::Float(words.map(f64::from_bits).collect()),
            _ => return Err("unknown TCZD column kind".into()),
        });
        at += rows * 8;
    }
    Ok(cols)
}

fn write_plain(cols: &[Column]) -> Vec<u8> {
    let rows = cols.first().map_or(0, |c| c.len());
    let mut out = b"TCZD".to_vec();
    out.extend_from_slice(&(cols.len() as u32).to_le_bytes());
    out.extend_from_slice(&(rows as u64).to_le_bytes());
    out.extend(cols.iter().map(|c| matches!(c, Column::Float(_)) as u8));
    for c in cols {
        for w in to_bits_column(c) {
            out.extend_from_slice(&w.to_le_bytes());
        }
    }
    out
}

fn flag<T: std::str::FromStr>(args: &[String], name: &str, default: T) -> T {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).and_then(|v| v.parse().ok()).unwrap_or(default)
}

fn run(args: &[String]) -> Result<(), String> {
    let usage = "usage: tczp encode IN.tczd OUT.tczp [--plan-from F.tcz] [--level L] [--block-rows N] [--learn-rows N] [--threads N] [--zstd-gate]\n       tczp repack IN.tcz OUT.tczp [--level L] [--learn-rows N] [--threads N]\n       tczp decode IN.tczp OUT.tczd [--threads N]\n       tczp bench IN.tczp [--threads N] [--repeat R]\n       tczp wrap IN.tczp OUT.tczp2 [--no-crc]\n       tczp locate IN.tczp2\n       tczp block HEADER INDEX BLOCK OUT.tczd\n  encode and repack write TCZP2 with --format 2 (block checksums unless --no-crc); decode reads both";
    let cmd = args.get(1).ok_or(usage)?;
    let path = |i: usize| args.get(i).cloned().ok_or_else(|| usage.to_string());
    let read = |p: String| std::fs::read(&p).map_err(|e| format!("{p}: {e}"));
    let threads = flag(args, "--threads", 1usize);
    let level = flag(args, "--level", 19i32);
    let learn_rows = flag(args, "--learn-rows", 2048usize);
    let v2 = flag(args, "--format", 1u32) == 2;
    let checksums = !args.iter().any(|a| a == "--no-crc");
    let finish = |v1: Vec<u8>| -> Result<Vec<u8>, String> { if v2 { tczp::v2::wrap(&v1, checksums).map_err(|e| e.0) } else { Ok(v1) } };
    let report = |out: &[u8], info: &tczp::Info, wall: f64, cpu: f64, values: usize, dropped: Option<usize>| {
        let dropped = dropped.map_or(String::new(), |d| format!(", \"plan_dropped\": {d}"));
        println!(
            "{{\"bytes\": {}, \"tcz2_bytes\": {}, \"blocks\": {}, \"pooled_blocks\": {}, \"classes\": {}, \"wall_s\": {wall:.4}, \"cpu_s\": {cpu:.4}, \"values\": {values}, \"peak_rss_bytes\": {}{dropped}}}",
            out.len(), info.tcz2_bytes, info.blocks, info.pooled_blocks, info.classes, peak_rss_bytes()
        );
    };
    match cmd.as_str() {
        "encode" => {
            let cols = read_plain(&read(path(2)?)?)?;
            let template = match args.iter().position(|a| a == "--plan-from") {
                Some(i) => Some(read(args.get(i + 1).cloned().ok_or(usage)?)?),
                None => None,
            };
            let head = match &template {
                Some(t) => Some(tcz::parse(t).map_err(|e| e.0)?),
                None => None,
            };
            let plan = head.as_ref().map(|h| (&h.plan, h.types.as_slice()));
            let mut o = Options { block_rows: flag(args, "--block-rows", 4096), level, threads, learn_rows, ..Options::default() };
            if args.iter().any(|a| a == "--zstd-gate") {
                o.allow.push(tcz::encode::GATED);
            }
            let (w0, c0) = (Instant::now(), cpu_seconds());
            let (tcz2, dropped) = encode(&cols, plan, &o).map_err(|e| e.0)?;
            let (out, info) = tczp::from_tcz2(&tcz2, level, learn_rows, threads).map_err(|e| e.0)?;
            let out = finish(out)?;
            let (wall, cpu) = (w0.elapsed().as_secs_f64(), cpu_seconds() - c0);
            std::fs::write(path(3)?, &out).map_err(|e| e.to_string())?;
            report(&out, &info, wall, cpu, cols.len() * cols.first().map_or(0, |c| c.len()), plan.map(|_| dropped));
            Ok(())
        }
        "repack" => {
            let raw = read(path(2)?)?;
            let (w0, c0) = (Instant::now(), cpu_seconds());
            let (out, info) = tczp::from_tcz2(&raw, level, learn_rows, threads).map_err(|e| e.0)?;
            let out = finish(out)?;
            let (wall, cpu) = (w0.elapsed().as_secs_f64(), cpu_seconds() - c0);
            std::fs::write(path(3)?, &out).map_err(|e| e.to_string())?;
            report(&out, &info, wall, cpu, 0, None);
            Ok(())
        }
        "decode" => {
            let raw = read(path(2)?)?;
            let (cols, _) = tczp::decode_with(&raw, threads).map_err(|e| e.0)?;
            std::fs::write(path(3)?, write_plain(&cols)).map_err(|e| e.to_string())
        }
        "bench" => {
            let raw = read(path(2)?)?;
            let repeat = flag(args, "--repeat", 5usize).max(1);
            let (mut walls, mut cpus) = (vec![], vec![]);
            let (mut check, mut values, mut payload) = (0u64, 0usize, 0usize);
            for _ in 0..repeat {
                let (w0, c0) = (Instant::now(), cpu_seconds());
                let (cols, p) = tczp::decode_with(&raw, threads).map_err(|e| e.0)?;
                for c in &cols {
                    check = to_bits_column(c).iter().fold(check, |a, &b| a.wrapping_add(b));
                }
                values = cols.iter().map(|c| c.len()).sum();
                payload = p;
                walls.push(w0.elapsed().as_secs_f64());
                cpus.push(cpu_seconds() - c0);
            }
            walls.sort_by(f64::total_cmp);
            cpus.sort_by(f64::total_cmp);
            let wall = walls[repeat / 2];
            println!(
                "{{\"bytes\": {}, \"payload_bytes\": {payload}, \"values\": {values}, \"threads\": {threads}, \"wall_s\": {wall:.5}, \"cpu_s\": {:.5}, \"million_values_per_s\": {:.1}, \"checksum\": {check}, \"peak_rss_bytes\": {}}}",
                raw.len(), cpus[repeat / 2], values as f64 / wall / 1e6, peak_rss_bytes()
            );
            Ok(())
        }
        "wrap" => {
            let out = tczp::v2::wrap(&read(path(2)?)?, checksums).map_err(|e| e.0)?;
            std::fs::write(path(3)?, out).map_err(|e| e.to_string())
        }
        "locate" => {
            let (header, blocks) = tczp::v2::locate(&read(path(2)?)?).map_err(|e| e.0)?;
            let spans: Vec<String> = blocks.iter().map(|b| format!("[{}, {}]", b.start, b.end)).collect();
            println!("{{\"header\": {header}, \"blocks\": [{}]}}", spans.join(", "));
            Ok(())
        }
        "block" => {
            let index: usize = path(3)?.parse().map_err(|_| usage.to_string())?;
            let cols = tczp::v2::decode_block(&read(path(2)?)?, index, &read(path(4)?)?).map_err(|e| e.0)?;
            std::fs::write(path(5)?, write_plain(&cols)).map_err(|e| e.to_string())
        }
        _ => Err(usage.into()),
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if let Err(e) = run(&args) {
        eprintln!("{e}");
        std::process::exit(1);
    }
}
