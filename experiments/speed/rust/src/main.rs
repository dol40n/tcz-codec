//! Command line: decode, encode and benchmark TCZ2 files.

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
    let usage = "usage: tcz decode IN.tcz OUT.tczd [--threads N]\n       tcz encode IN.tczd OUT.tcz [--plan-from F.tcz] [--level L] [--block-rows N] [--checksum] [--threads N] [--zstd-gate]\n       tcz bench IN.tcz [--threads N] [--repeat R]\n       tcz speed IN.tczd OUT.tcz --mode d|mix38|mix32 --log LOG.json [--block-rows N] [--level L] [--backend3]\n       tcz read IN.tcz
       tcz scalecheck IN.tczd OUT.json | tcz selftest OUT.json | tcz records IN.tcz OUT.tsv | tcz boundcheck OUT.json [IN.tczd]
       --score-bound (any command): SCORE-BOUND in the stock scale search
       --exact-ladder (any command): EXACT-LADDER in choose_scale";
    let cmd = args.get(1).ok_or(usage)?;
    let path = |i: usize| args.get(i).cloned().ok_or_else(|| usage.to_string());
    let read = |p: String| std::fs::read(&p).map_err(|e| format!("{p}: {e}"));
    let threads = flag(args, "--threads", 1usize);
    tcz::ladder::set(args.iter().any(|a| a == "--exact-ladder"));
    tcz::bound::set(args.iter().any(|a| a == "--score-bound"));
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
        "speed" => {
            let cols = read_plain(&read(path(2)?)?)?;
            let mode = match args.iter().position(|a| a == "--mode").and_then(|i| args.get(i + 1)).map(|s| s.as_str()) {
                Some("d") => tcz::speed::Mode::Direct,
                Some("mix38") => tcz::speed::Mode::Mix { refine_blocks: 0 },
                Some("mix32") => tcz::speed::Mode::Mix { refine_blocks: 16 },
                _ => return Err(usage.into()),
            };
            if ["--plan-from", "--checksum", "--zstd-gate", "--threads"].iter().any(|f| args.iter().any(|a| a == f)) {
                return Err("speed takes no plan, checksum, gate or thread options".into());
            }
            let o = Options { block_rows: flag(args, "--block-rows", 4096), level: flag(args, "--level", 19), ..Options::default() };
            let (u0, s0, _) = tcz::counters::rusage();
            let w0 = Instant::now();
            let mut clock = tcz::speed::Clock::start();
            let backend3 = args.iter().any(|a| a == "--backend3");
            let (out, dec) = tcz::speed::encode(&cols, mode, backend3, &o, &mut clock).map_err(|e| e.0)?;
            let wall = w0.elapsed().as_secs_f64();
            let (u1, s1, rss) = tcz::counters::rusage();
            std::fs::write(path(3)?, &out).map_err(|e| e.to_string())?;
            let phases: Vec<String> = clock.marks.iter().map(|(n, u, s, w)| format!("\"{n}\": {{\"user_s\": {u:.4}, \"sys_s\": {s:.4}, \"wall_s\": {w:.4}}}")).collect();
            let counts: Vec<String> = tcz::counters::snapshot().iter().map(|(n, v)| format!("\"{n}\": {v}")).collect();
            let summary = format!(
                "{{\"bytes\": {}, \"backend3\": {backend3}, \"encode_user_s\": {:.4}, \"encode_sys_s\": {:.4}, \"encode_wall_s\": {wall:.4}, \"peak_rss_kib_after_encode\": {rss}, \"pairs\": {}, \"phases\": {{{}}}, \"counters\": {{{}}}, \"ladder\": {}, \"bound\": {}}}",
                out.len(), u1 - u0, s1 - s0, dec.iter().filter(|d| d.pair).count(), phases.join(", "), counts.join(", "), tcz::ladder::json(), tcz::bound::json()
            );
            let log = args.iter().position(|a| a == "--log").and_then(|i| args.get(i + 1)).ok_or(usage)?;
            std::fs::write(log, format!("{{\"summary\": {summary},\n\"decisions\": {}}}\n", tcz::speed::decisions_json(&dec))).map_err(|e| e.to_string())?;
            println!("{summary}");
            Ok(())
        }
        "scalecheck" | "selftest" => {
            let (json, ok) = if cmd == "selftest" { tcz::ladder::selftest() } else { tcz::ladder::scalecheck(&read_plain(&read(path(2)?)?)?) };
            std::fs::write(path(if cmd == "selftest" { 2 } else { 3 })?, &json).map_err(|e| e.to_string())?;
            println!("{}", json.split("\"row_fields\"").next().unwrap_or(""));
            if ok { Ok(()) } else { Err(format!("{cmd}: differences found")) }
        }
        "boundcheck" => {
            let cols = match args.get(3).filter(|a| !a.starts_with("--")) {
                Some(p) => Some(read_plain(&read(p.clone())?)?),
                None => None,
            };
            let (json, ok) = tcz::bound::boundcheck(cols.as_deref());
            std::fs::write(path(2)?, &json).map_err(|e| e.to_string())?;
            println!("{}", json.split("\"row_fields\"").next().unwrap_or(""));
            if ok { Ok(()) } else { Err("boundcheck: differences found".into()) }
        }
        "records" => {
            let list = tcz::records::listing(&read(path(2)?)?).map_err(|e| e.0)?;
            std::fs::write(path(3)?, list).map_err(|e| e.to_string())
        }
        "read" => {
            let raw = read(path(2)?)?;
            let (u0, s0, _) = tcz::counters::rusage();
            let w0 = Instant::now();
            let (cols, _) = tcz::decode_with(&raw, 1).map_err(|e| e.0)?;
            let w1 = w0.elapsed().as_secs_f64();
            let (u1, s1, _) = tcz::counters::rusage();
            let mut check = 0u64;
            for c in &cols {
                check = to_bits_column(c).iter().fold(check, |a, &b| a.wrapping_add(b));
            }
            let w2 = w0.elapsed().as_secs_f64();
            let (u2, s2, rss) = tcz::counters::rusage();
            println!(
                "{{\"bytes\": {}, \"decode_user_s\": {:.4}, \"decode_sys_s\": {:.4}, \"decode_wall_s\": {w1:.4}, \"control_user_s\": {:.4}, \"control_sys_s\": {:.4}, \"control_wall_s\": {:.4}, \"checksum\": {check}, \"peak_rss_kib\": {rss}}}",
                raw.len(), u1 - u0, s1 - s0, u2 - u1, s2 - s1, w2 - w1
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
