//! TCZD column files and P4 record listings.

pub enum Col {
    Int(Vec<i64>),
    Float(Vec<f64>),
}

impl Col {
    pub fn len(&self) -> usize {
        match self {
            Col::Int(v) => v.len(),
            Col::Float(v) => v.len(),
        }
    }
}

pub fn read_tczd(raw: &[u8]) -> Result<Vec<Col>, String> {
    if raw.len() < 16 || &raw[..4] != b"TCZD" {
        return Err("not a TCZD file".into());
    }
    let ncols = u32::from_le_bytes(raw[4..8].try_into().unwrap()) as usize;
    let rows = u64::from_le_bytes(raw[8..16].try_into().unwrap()) as usize;
    if ncols.checked_mul(rows).and_then(|n| n.checked_mul(8)).and_then(|n| n.checked_add(16 + ncols)) != Some(raw.len()) {
        return Err("TCZD size does not match its header".into());
    }
    let mut at = 16 + ncols;
    let mut cols = Vec::with_capacity(ncols);
    for &k in &raw[16..16 + ncols] {
        let w = raw[at..at + 8 * rows].chunks_exact(8).map(|w| u64::from_le_bytes(w.try_into().unwrap()));
        cols.push(match k {
            0 => Col::Int(w.map(|x| x as i64).collect()),
            1 => Col::Float(w.map(f64::from_bits).collect()),
            _ => return Err("unknown TCZD column kind".into()),
        });
        at += 8 * rows;
    }
    Ok(cols)
}

pub fn write_tczd(cols: &[Col]) -> Vec<u8> {
    let rows = cols.first().map_or(0, |c| c.len());
    let mut out = b"TCZD".to_vec();
    out.extend((cols.len() as u32).to_le_bytes());
    out.extend((rows as u64).to_le_bytes());
    out.extend(cols.iter().map(|c| matches!(c, Col::Float(_)) as u8));
    for c in cols {
        match c {
            Col::Int(v) => v.iter().for_each(|x| out.extend(x.to_le_bytes())),
            Col::Float(v) => v.iter().for_each(|x| out.extend(x.to_bits().to_le_bytes())),
        }
    }
    out
}

#[derive(Clone, Copy)]
pub struct Rec {
    pub flags: u8,
    pub rec_len: usize,
    pub payload_len: usize,
}

pub struct Listing {
    pub header: usize,
    pub file: usize,
    pub nch: usize,
    pub recs: Vec<Rec>,
}

impl Listing {
    pub fn get(&self, block: usize, ch: usize) -> Rec {
        self.recs[block * self.nch + ch]
    }
}

pub fn read_listing(text: &str) -> Result<Listing, String> {
    let mut lines = text.lines();
    let head: Vec<&str> = lines.next().ok_or("empty listing")?.split_whitespace().collect();
    let num = |key: &str| head.iter().position(|w| *w == key).and_then(|i| head.get(i + 1)).and_then(|v| v.parse::<usize>().ok());
    let (header, file) = (num("header").ok_or("no header length")?, num("file").ok_or("no file length")?);
    lines.next();
    let (mut recs, mut nch, mut last) = (Vec::new(), 0, (0usize, 0usize));
    for (i, l) in lines.enumerate() {
        let f: Vec<usize> = l.split('\t').take(5).map(|x| x.parse().map_err(|_| format!("bad line {l}"))).collect::<Result<_, _>>()?;
        if f.len() != 5 {
            return Err(format!("short line {l}"));
        }
        let same = f[0] == last.0;
        if i > 0 && same && f[1] != last.1 + 1 || !same && (f[1] != 0 || f[0] != last.0 + 1) {
            return Err(format!("listing order at {l}"));
        }
        if f[0] == 0 {
            nch = nch.max(f[1] + 1);
        }
        last = (f[0], f[1]);
        recs.push(Rec { flags: f[2] as u8, rec_len: f[3], payload_len: f[4] });
    }
    if nch == 0 || recs.len() % nch != 0 {
        return Err("listing is not a full grid".into());
    }
    Ok(Listing { header, file, nch, recs })
}
