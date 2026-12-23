//! LV01 research tool (trusted inputs only).

use levels01::ceiling::{self, BLOCK_HEADER, BR, TIME_FLAGS, VIEW_FLAGS};
use levels01::io::{read_listing, read_tczd, write_tczd, Col};
use levels01::{bench, repr};
use std::fs;
use std::time::Instant;

fn fail(msg: String) -> ! {
    eprintln!("error: {msg}");
    std::process::exit(2)
}

fn load(path: &str) -> Vec<Col> {
    read_tczd(&fs::read(path).unwrap_or_else(|e| fail(format!("{path}: {e}")))).unwrap_or_else(|e| fail(e))
}

fn dlisting(cols: &[Col]) -> String {
    let rows = cols[0].len();
    let mut s = String::from("# header 0 header_crc32 0 prefixes 0 bodies 0 file 0\nblock\tch\tflags\trec_len\tpayload_len\tcrc32\n");
    for (b, st) in (0..rows).step_by(BR).enumerate() {
        let e = (st + BR).min(rows);
        for (ch, c) in cols.iter().enumerate() {
            let (n, f) = match c {
                Col::Int(v) => (pco::standalone::simple_compress(&v[st..e], &pco::ChunkConfig::default()).unwrap().len(), TIME_FLAGS),
                Col::Float(v) => (repr::pco_f64(&v[st..e]).len(), VIEW_FLAGS),
            };
            s.push_str(&format!("{b}\t{ch}\t{f}\t{}\t{n}\t0\n", 1 + repr::uv_len(n as u64) + n));
        }
    }
    s
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a.get(1).map(String::as_str) {
        Some("synth") if a.len() == 3 => fs::write(&a[2], write_tczd(&levels01::synth::columns())).unwrap(),
        Some("dlisting") if a.len() == 4 => fs::write(&a[3], dlisting(&load(&a[2]))).unwrap(),
        Some("ceiling") if a.len() == 5 => {
            let t = Instant::now();
            let cols = load(&a[2]);
            let d = read_listing(&fs::read_to_string(&a[3]).unwrap_or_else(|e| fail(e.to_string()))).unwrap_or_else(|e| fail(e));
            let checked = ceiling::check_direct(&cols, &d).unwrap_or_else(|e| fail(e));
            let (mut blocks, mut cj, mut records) = (String::from(BLOCK_HEADER), Vec::new(), 0usize);
            for (ch, c) in cols.iter().enumerate() {
                if let Col::Float(x) = c {
                    cj.push(ceiling::column(ch, x, &d, &mut blocks, &mut records).unwrap_or_else(|e| fail(format!("column {ch}: {e}"))));
                }
            }
            fs::create_dir_all(&a[4]).unwrap();
            fs::write(format!("{}/blocks.tsv", a[4]), blocks).unwrap();
            let summary = format!(
                "{{\"rows\":{},\"columns\":{},\"direct_records_checked\":{checked},\"d_header\":{},\"d_file\":{},\"records_verified\":{records},\"wall_s\":{:.3},\"columns_json\":[\n{}\n]}}\n",
                cols[0].len(), cols.len(), d.header, d.file, t.elapsed().as_secs_f64(), cj.join(",\n"));
            fs::write(format!("{}/columns.json", a[4]), summary).unwrap();
            println!("ok direct_records_checked {checked} records_verified {records}");
        }
        Some("write") if a.len() == 6 => {
            let m = bench::mode(&a[4]).unwrap_or_else(|| fail(format!("unknown mode {}", a[4])));
            let raw = fs::read(&a[2]).unwrap_or_else(|e| fail(e.to_string()));
            let j = bench::write(&raw, &a[3], m, &a[4]);
            fs::write(&a[5], &j).unwrap();
            println!("{j}");
        }
        Some("read") if a.len() == 5 || a.len() == 6 && a[5] == "all" => {
            let raw = fs::read(&a[2]).unwrap_or_else(|e| fail(e.to_string()));
            let (j, exact) = bench::read(&raw, &a[3], a.len() == 6, &a[2]);
            fs::write(&a[4], &j).unwrap();
            println!("{j}");
            if !exact {
                fail("restore is not bit-exact".into());
            }
        }
        _ => fail("usage: levels synth OUT | dlisting IN OUT | ceiling IN D.tsv OUTDIR | write IN OUT MODE JSON | read LV IN JSON [all]".into()),
    }
}
