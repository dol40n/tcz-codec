//! Column types: how int64 channels map back to the user's int64/float64 columns.

use crate::{err, Result};

pub const INT: u8 = 0;
pub const FLOAT_DEC: u8 = 1;
pub const FLOAT_BITS: u8 = 2;
pub const FLOAT_DEC_MASK: u8 = 3;
pub const FLOAT_SCALED: u8 = 4;
pub const HAS_MASK: u8 = 1;
pub const HAS_CORR: u8 = 2;

const SPECIAL_BITS: [(i64, u64); 5] = [
    (1, 0x7FF8000000000000),
    (2, 0x7FF0000000000000),
    (3, 0xFFF0000000000000),
    (4, 0x8000000000000000),
    (5, 0xFFF8000000000000),
];

const POW10: [f64; 16] = [1e0, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10, 1e11, 1e12, 1e13, 1e14, 1e15];

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ColType {
    pub kind: u8,
    pub exp: u8,
    pub div: u64,
    pub flags: u8,
}

impl ColType {
    pub fn n_extras(&self) -> usize {
        match self.kind {
            FLOAT_DEC_MASK => 1,
            FLOAT_SCALED => (self.flags & 3).count_ones() as usize,
            _ => 0,
        }
    }

    pub fn validate(&self) -> Result<()> {
        let ok = match self.kind {
            INT | FLOAT_BITS => true,
            FLOAT_DEC | FLOAT_DEC_MASK => self.exp <= 15,
            FLOAT_SCALED => self.exp <= 15 && self.div >= 1 && self.div < 1 << 53,
            _ => false,
        };
        if ok { Ok(()) } else { Err(err("unknown column type")) }
    }

    pub fn scale(&self) -> f64 {
        self.div as f64 * POW10[self.exp as usize]
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum Column {
    Int(Vec<i64>),
    Float(Vec<f64>),
}

impl Column {
    pub fn len(&self) -> usize {
        match self {
            Column::Int(v) => v.len(),
            Column::Float(v) => v.len(),
        }
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }
}

/// `extras` are the column's extra channels: exception mask first, then ulp correction.
pub fn from_ints(t: &ColType, values: Vec<i64>, extras: &[&[i64]]) -> Result<Column> {
    match t.kind {
        INT => return Ok(Column::Int(values)),
        FLOAT_BITS => return Ok(Column::Float(values.into_iter().map(|b| f64::from_bits(b as u64)).collect())),
        _ => {}
    }
    let m = t.scale();
    let mut bits: Vec<u64> = values.iter().map(|&k| (k as f64 / m).to_bits()).collect();
    let mut it = extras.iter();
    let code = if t.kind == FLOAT_DEC_MASK || t.flags & HAS_MASK != 0 { it.next() } else { None };
    if t.kind == FLOAT_SCALED && t.flags & HAS_CORR != 0 {
        let corr = it.next().ok_or_else(|| err("missing correction channel"))?;
        for (b, &c) in bits.iter_mut().zip(corr.iter()) {
            *b = b.wrapping_add(c as u64);
        }
    }
    if let Some(code) = code {
        for (b, &c) in bits.iter_mut().zip(code.iter()) {
            if c != 0 {
                let special = SPECIAL_BITS.iter().find(|(k, _)| *k == c).ok_or_else(|| err("invalid exception code"))?;
                *b = special.1;
            }
        }
    }
    Ok(Column::Float(bits.into_iter().map(f64::from_bits).collect()))
}

pub fn to_bits_column(c: &Column) -> Vec<u64> {
    match c {
        Column::Int(v) => v.iter().map(|&x| x as u64).collect(),
        Column::Float(v) => v.iter().map(|x| x.to_bits()).collect(),
    }
}
