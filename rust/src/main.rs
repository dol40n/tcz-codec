//! Command line: decode, encode and benchmark TCZ2 files.
//!
//! Plain column files (`.tczd`) are: b"TCZD", u32 ncols, u64 rows, ncols kind bytes (0 int64, 1 float64),
//! then each column's values as little-endian 8-byte words, column after column.

use std::time::Instant;
use tcz::encode::{encode, Options};
use tcz::float::{to_bits_column, Column};

fn cpu_seconds() -> f64 {
    let mut u: libc::rusage = unsafe { std::mem::zeroed() };
    unsafe { libc::getrusage(libc::RUSAGE_SELF, &mut u) };
    let t = |v: libc::timeval| v.tv_sec as f64 + v.tv_usec as f64 * 1e-6;
    t(u.ru_utime) + t(u.ru_stime)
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
    let kinds = &raw[16..16 + ncols];
    let mut at = 16 + ncols;
    let mut cols = Vec::with_capacity(ncols);
    for &k in kinds {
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
    let usage = "usage: tcz decode IN.tcz OUT.tczd [--threads N]\n       tcz encode IN.tczd OUT.tcz [--plan-from F.tcz] [--level L] [--block-rows N] [--checksum] [--threads N] [--zstd-gate]\n       tcz bench IN.tcz [--threads N] [--repeat R]";
    let cmd = args.get(1).ok_or(usage)?;
    let path = |i: usize| args.get(i).cloned().ok_or_else(|| usage.to_string());
    let read = |p: String| std::fs::read(&p).map_err(|e| format!("{p}: {e}"));
    let threads = flag(args, "--threads", 1usize);
    match cmd.as_str() {
        "decode" => {
            let raw = read(path(2)?)?;
            let (cols, _) = tcz::decode_with(&raw, threads).map_err(|e| e.0)?;
            std::fs::write(path(3)?, write_plain(&cols)).map_err(|e| e.to_string())
        }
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
            let o = Options {
                block_rows: flag(args, "--block-rows", 4096),
                level: flag(args, "--level", 19),
                checksum: args.iter().any(|a| a == "--checksum"),
                threads,
                ..Options::default()
            };
            let mut o = o;
            if args.iter().any(|a| a == "--zstd-gate") {
                o.allow.push(tcz::encode::GATED);
            }
            let (w0, c0) = (Instant::now(), cpu_seconds());
            let (out, dropped) = encode(&cols, plan, &o).map_err(|e| e.0)?;
            let (wall, cpu) = (w0.elapsed().as_secs_f64(), cpu_seconds() - c0);
            std::fs::write(path(3)?, &out).map_err(|e| e.to_string())?;
            let values = cols.len() * cols.first().map_or(0, |c| c.len());
            println!("{{\"bytes\": {}, \"wall_s\": {wall:.4}, \"cpu_s\": {cpu:.4}, \"values\": {values}, \"plan_dropped\": {dropped}}}", out.len());
            Ok(())
        }
        "bench" => {
            let raw = read(path(2)?)?;
            let repeat = flag(args, "--repeat", 5usize).max(1);
            let mut walls = vec![];
            let mut cpus = vec![];
            let mut check = 0u64;
            let mut values = 0usize;
            for _ in 0..repeat {
                let (w0, c0) = (Instant::now(), cpu_seconds());
                let (cols, _) = tcz::decode_with(&raw, threads).map_err(|e| e.0)?;
                for c in &cols {
                    check = to_bits_column(c).iter().fold(check, |a, &b| a.wrapping_add(b));
                }
                values = cols.iter().map(|c| c.len()).sum();
                walls.push(w0.elapsed().as_secs_f64());
                cpus.push(cpu_seconds() - c0);
            }
            walls.sort_by(f64::total_cmp);
            cpus.sort_by(f64::total_cmp);
            let wall = walls[repeat / 2];
            println!(
                "{{\"bytes\": {}, \"values\": {values}, \"threads\": {threads}, \"wall_s\": {wall:.5}, \"cpu_s\": {:.5}, \"million_values_per_s\": {:.1}, \"checksum\": {check}}}",
                raw.len(), cpus[repeat / 2], values as f64 / wall / 1e6
            );
            Ok(())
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
