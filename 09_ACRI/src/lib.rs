// =============================================================================
// ACRI Calculator - Rust Implementation v2 (Optimized)
// Applied Composite Regulatory Index (Thi et al., 2023)
//
// Key optimisations vs v1:
//   - String interning: every unique string stored once, referenced by u32 id
//   - Compact HashMap keys: (u32,u32,u32,i16,u8) ≈ 15 bytes vs 5×String ≈ 200+
//   - Streaming CSV writer: results written per-batch, not held in memory
//   - Removed unused crates: tokio, nalgebra, serde, tracing, thiserror
//   - Polars minimal features: only parquet + csv
// =============================================================================

use anyhow::{Context, Result};
use chrono::Local;
use polars::prelude::*;
use std::collections::{HashMap, HashSet};
use std::io::{BufWriter, Write};
use std::path::{Path, PathBuf};
use std::time::Instant;

// =============================================================================
// STRING INTERNER — store each unique string once
// =============================================================================

#[derive(Default)]
pub struct Interner {
    map: HashMap<String, u32>,
    vec: Vec<String>,
}

impl Interner {
    pub fn intern(&mut self, s: &str) -> u32 {
        if let Some(&id) = self.map.get(s) {
            return id;
        }
        let id = self.vec.len() as u32;
        self.vec.push(s.to_owned());
        self.map.insert(s.to_owned(), id);
        id
    }

    #[inline]
    pub fn resolve(&self, id: u32) -> &str {
        &self.vec[id as usize]
    }

    pub fn len(&self) -> usize {
        self.vec.len()
    }
}

// =============================================================================
// NTM GROUP DEFINITIONS
// =============================================================================

/// SPS group labels (A-series), sorted
const SPS_GROUPS: &[&str] = &["A1", "A2", "A3", "A4", "A5", "A6", "A8", "A9"];
/// TBT group labels (B-series), sorted
const TBT_GROUPS: &[&str] = &["B1", "B2", "B3", "B4", "B6", "B7", "B8", "B9"];

/// Map an NTM code (e.g. "A14") to its 2-char group id (e.g. group_idx for "A1")
/// Returns `None` if the code doesn't belong to any known group.
fn ntm_group_from_code(code: &str) -> Option<&'static str> {
    let prefix: String = code.chars().take(2).collect();
    // Check SPS
    for &g in SPS_GROUPS {
        if prefix == g { return Some(g); }
    }
    // Check TBT
    for &g in TBT_GROUPS {
        if prefix == g { return Some(g); }
    }
    None
}

#[inline]
fn ntm_type_from_group(group: &str) -> &'static str {
    if group.starts_with('A') { "SPS" } else { "TBT" }
}

#[inline]
fn group_slot(ntm_type: &str, idx: u8) -> u8 {
    if ntm_type == "SPS" { idx } else { 8 + idx }
}

fn groups_for_type(ntm_type: &str) -> &'static [&'static str] {
    match ntm_type {
        "SPS" => SPS_GROUPS,
        "TBT" => TBT_GROUPS,
        _ => &[],
    }
}

fn group_index(ntm_type: &str, group: &str) -> Option<usize> {
    groups_for_type(ntm_type).iter().position(|&g| g == group)
}

// =============================================================================
// COMPACT DATA STRUCTURES
// =============================================================================

/// 5-tuple key for the grouped map: (reporter, partner, hscode, year, group_idx)
type GKey = (u32, u32, u32, i16, u8);
/// 4-tuple key for the all-partners map: (reporter, hscode, year, group_idx)
type DKey = (u32, u32, i16, u8);

// =============================================================================
// ACRI RESULT (written directly, not stored)
// =============================================================================

pub struct AcriRow {
    pub exporter_id: u32,
    pub importer_id: u32,
    pub product_id: u32,
    pub year: i16,
    pub ntm_type: &'static str,
    pub acri: f64,
    pub cos_theta: f64,
    pub d_norm: f64,
    pub f_norm: f64,
    pub t_norm: f64,
}

impl AcriRow {
    pub fn csv_header() -> &'static str {
        "exporter,importer,product,year,ntm_type,acri,cos_theta,d_norm,f_norm,t_norm"
    }

    pub fn write_csv(&self, w: &mut impl Write, intern: &Interner) -> std::io::Result<()> {
        writeln!(w, "{},{},{},{},{},{:.6},{:.6},{:.6},{:.6},{:.6}",
            intern.resolve(self.exporter_id),
            intern.resolve(self.importer_id),
            intern.resolve(self.product_id),
            self.year,
            self.ntm_type,
            self.acri,
            self.cos_theta,
            self.d_norm,
            self.f_norm,
            self.t_norm,
        )
    }
}

// =============================================================================
// ACRI PROCESSOR
// =============================================================================

pub struct AcriProcessor {
    pub intern: Interner,
    /// (reporter, partner, hscode, year, group_idx) → count
    grouped: HashMap<GKey, f64>,
    /// (reporter, hscode, year, group_idx) → count  (all partners summed)
    domestic: HashMap<DKey, f64>,
    /// interned IDs for "World" and "WLD"
    world_id: u32,
    wld_id: u32,
    /// unique sets for summary / combination generation
    pub reporters: HashSet<u32>,
    pub partners: HashSet<u32>,
    pub products: HashSet<u32>,
    pub years: Vec<i16>,
    pub n_records: usize,
    pub n_ntm_codes: usize,
}

impl AcriProcessor {
    /// Load data and build lookup maps.
    pub fn new(path: &Path, ntm_var: Option<&str>) -> Result<Self> {
        let start = Instant::now();
        eprintln!("Loading data from: {}", path.display());

        let ext = path.extension().and_then(|e| e.to_str()).unwrap_or("");
        let mut intern = Interner::default();
        let world_id = intern.intern("World");
        let wld_id = intern.intern("WLD");

        let mut grouped: HashMap<GKey, f64> = HashMap::new();
        let mut domestic: HashMap<DKey, f64> = HashMap::new();
        let mut reporters_set: HashSet<u32> = HashSet::new();
        let mut partners_set: HashSet<u32> = HashSet::new();
        let mut products_set: HashSet<u32> = HashSet::new();
        let mut years_set: HashSet<i16> = HashSet::new();
        let mut ntm_codes_set: HashSet<String> = HashSet::new();
        let mut n_records: usize = 0;

        // --- Load via Polars ---
        let df = match ext.to_lowercase().as_str() {
            "parquet" => {
                let file = std::fs::File::open(path).context("Cannot open parquet")?;
                ParquetReader::new(file).finish().context("Cannot read parquet")?
            }
            "csv" => {
                let file = std::fs::File::open(path).context("Cannot open CSV")?;
                CsvReader::new(file)
                    .finish()
                    .context("Cannot read CSV")?
            }
            other => anyhow::bail!("Unsupported format: '{}'. Use .parquet or .csv", other),
        };

        // Extract columns
        let col_reporter = df.column("Reporter").context("No 'Reporter' column")?
            .str().context("'Reporter' not string type")?;
        let col_partner = df.column("Partner").context("No 'Partner' column")?
            .str().context("'Partner' not string type")?;
        let col_hscode = df.column("HSCode").context("No 'HSCode' column")?
            .str().context("'HSCode' not string type")?;
        let col_ntmcode = df.column("NTMCode").context("No 'NTMCode' column")?
            .str().context("'NTMCode' not string type")?;

        // Year: handle i16 / i32 / i64
        let col_year = df.column("Year").context("No 'Year' column")?;
        let years_i16: Vec<Option<i16>> = match col_year.dtype() {
            DataType::Int16 => col_year.i16()?.into_iter().collect(),
            DataType::Int32 => col_year.i32()?.into_iter().map(|o: Option<i32>| o.map(|v| v as i16)).collect(),
            DataType::Int64 => col_year.i64()?.into_iter().map(|o: Option<i64>| o.map(|v| v as i16)).collect(),
            dt => anyhow::bail!("'Year' has unsupported type: {:?}", dt),
        };

        // Optional NTM count column
        let ntm_var = ntm_var.unwrap_or("ntm_FullCov_nonH");
        let col_ntm_count = df.column(ntm_var).ok();

        let height = df.height();
        for i in 0..height {
            let rep = match col_reporter.get(i) { Some(v) => v, None => continue };
            let prt = match col_partner.get(i) { Some(v) => v, None => continue };
            let hs  = match col_hscode.get(i) { Some(v) => v, None => continue };
            let yr  = match years_i16[i] { Some(v) => v, None => continue };
            let ntm = match col_ntmcode.get(i) { Some(v) => v, None => continue };

            let grp = match ntm_group_from_code(ntm) { Some(g) => g, None => continue };
            let grp_type = ntm_type_from_group(grp);
            let grp_idx = match group_index(grp_type, grp) {
                Some(idx) => idx as u8,
                None => continue,
            };
            let slot = group_slot(grp_type, grp_idx);

            let count = if let Some(col) = col_ntm_count {
                match col.get(i).ok() {
                    Some(AnyValue::Float64(v)) => v,
                    Some(AnyValue::Float32(v)) => v as f64,
                    Some(AnyValue::Int64(v)) => v as f64,
                    Some(AnyValue::Int32(v)) => v as f64,
                    Some(AnyValue::Int16(v)) => v as f64,
                    Some(AnyValue::Int8(v)) => v as f64,
                    Some(AnyValue::UInt64(v)) => v as f64,
                    Some(AnyValue::UInt32(v)) => v as f64,
                    Some(AnyValue::UInt16(v)) => v as f64,
                    Some(AnyValue::UInt8(v)) => v as f64,
                    Some(AnyValue::Null) | None => 0.0,
                    _ => 0.0,
                }
            } else {
                1.0
            };

            let rep_id = intern.intern(rep);
            let prt_id = intern.intern(prt);
            let hs_id  = intern.intern(hs);

            reporters_set.insert(rep_id);
            partners_set.insert(prt_id);
            products_set.insert(hs_id);
            years_set.insert(yr);
            ntm_codes_set.insert(ntm.to_owned());

            *grouped.entry((rep_id, prt_id, hs_id, yr, slot)).or_insert(0.0) += count;
            *domestic.entry((rep_id, hs_id, yr, slot)).or_insert(0.0) += count;
            n_records += 1;
        }

        let mut years_vec: Vec<i16> = years_set.into_iter().collect();
        years_vec.sort();

        let elapsed = start.elapsed();
        eprintln!("  Loaded {} records in {:.2}s", n_records, elapsed.as_secs_f64());
        eprintln!("  Interned strings: {}", intern.len());
        eprintln!("  Grouped entries:  {} | Domestic entries: {}", grouped.len(), domestic.len());
        eprintln!("  Reporters: {} | Partners: {} | Products: {} | Years: {:?}",
            reporters_set.len(), partners_set.len(), products_set.len(), years_vec);

        Ok(Self {
            intern,
            grouped,
            domestic,
            world_id,
            wld_id,
            reporters: reporters_set,
            partners: partners_set,
            products: products_set,
            years: years_vec,
            n_records,
            n_ntm_codes: ntm_codes_set.len(),
        })
    }

    // -----------------------------------------------------------------------
    // Regulatory vector for a given (reporter, product, year, partner?)
    // -----------------------------------------------------------------------

    fn fill_vector(
        &self,
        reporter: u32,
        product: u32,
        year: i16,
        partner: Option<u32>,
        ntm_type: &str,
        out: &mut [f64],
    ) {
        let groups = groups_for_type(ntm_type);
        for (i, _) in groups.iter().enumerate() {
            let gi = group_slot(ntm_type, i as u8);
            out[i] = if let Some(prt) = partner {
                // Foreign vector: specific partner + World + WLD
                let mut total = 0.0f64;
                if let Some(&v) = self.grouped.get(&(reporter, prt, product, year, gi)) {
                    total += v;
                }
                if let Some(&v) = self.grouped.get(&(reporter, self.world_id, product, year, gi)) {
                    total += v;
                }
                if let Some(&v) = self.grouped.get(&(reporter, self.wld_id, product, year, gi)) {
                    total += v;
                }
                total
            } else {
                // Domestic vector: all partners summed
                self.domestic.get(&(reporter, product, year, gi)).copied().unwrap_or(0.0)
            };
        }
    }

    // -----------------------------------------------------------------------
    // Single ACRI calculation
    // -----------------------------------------------------------------------

    pub fn calculate(
        &self,
        exporter: u32,
        importer: u32,
        product: u32,
        year: i16,
        ntm_type: &str,
    ) -> AcriRow {
        let n = groups_for_type(ntm_type).len();
        let mut d = vec![0.0f64; n];
        let mut f = vec![0.0f64; n];
        let mut t = vec![0.0f64; n];

        // D = domestic regulatory vector of exporter
        self.fill_vector(exporter, product, year, None, ntm_type, &mut d);
        // F = foreign regulatory vector (importer → towards exporter)
        self.fill_vector(importer, product, year, Some(exporter), ntm_type, &mut f);
        // T = D + F
        for i in 0..n { t[i] = d[i] + f[i]; }

        let cos_theta = cosine_sim(&d, &t);
        let acri = 1.0 - cos_theta;

        let d_norm = norm(&d);
        let f_norm = norm(&f);
        let t_norm = norm(&t);

        AcriRow {
            exporter_id: exporter,
            importer_id: importer,
            product_id: product,
            year,
            ntm_type: if ntm_type == "SPS" { "SPS" } else { "TBT" },
            acri,
            cos_theta,
            d_norm,
            f_norm,
            t_norm,
        }
    }
}

// =============================================================================
// MATH HELPERS
// =============================================================================

#[inline]
fn norm(v: &[f64]) -> f64 {
    v.iter().map(|&x| x * x).sum::<f64>().sqrt()
}

#[inline]
fn cosine_sim(a: &[f64], b: &[f64]) -> f64 {
    let na = norm(a);
    let nb = norm(b);
    if na == 0.0 && nb == 0.0 { return 1.0; }
    if na == 0.0 || nb == 0.0 { return 0.0; }
    let dot: f64 = a.iter().zip(b.iter()).map(|(x, y)| x * y).sum();
    (dot / (na * nb)).clamp(0.0, 1.0)
}

// =============================================================================
// COMBINATION ITERATOR (no allocation of 1.6M structs)
// =============================================================================

pub struct Combinations {
    pub exporters: Vec<u32>,
    pub importer: u32,
    pub products: Vec<u32>,
    pub years: Vec<i16>,
}

impl Combinations {
    /// Build from processor (filters out World/WLD/self from partners → exporters)
    pub fn from_processor(proc: &AcriProcessor) -> Self {
        let importer = *proc.reporters.iter().next().unwrap();
        let mut exporters: Vec<u32> = proc.partners.iter()
            .filter(|&&p| p != importer && p != proc.world_id && p != proc.wld_id)
            .copied()
            .collect();
        exporters.sort();
        let mut products: Vec<u32> = proc.products.iter().copied().collect();
        products.sort();

        Combinations {
            exporters,
            importer,
            products,
            years: proc.years.clone(),
        }
    }

    pub fn total(&self) -> usize {
        self.exporters.len() * self.products.len() * self.years.len()
    }
}

// =============================================================================
// PIPELINE — streaming results to disk
// =============================================================================

pub fn run_pipeline(
    data_path: &Path,
    output_dir: Option<&Path>,
    ntm_types: &[&str],
    batch_size: usize,
) -> Result<()> {
    let start = Instant::now();
    let ts = Local::now().format("%Y%m%d_%H%M%S");
    eprintln!("\n{}", "=".repeat(70));
    eprintln!("ACRI CALCULATOR v2 — Rust Optimized");
    eprintln!("{}", "=".repeat(70));

    let proc = AcriProcessor::new(data_path, None)?;
    let combos = Combinations::from_processor(&proc);
    let total = combos.total();

    eprintln!("Importer:  {}", proc.intern.resolve(combos.importer));
    eprintln!("Exporters: {}", combos.exporters.len());
    eprintln!("Products:  {}", combos.products.len());
    eprintln!("Years:     {:?}", combos.years);
    eprintln!("Total combinations per NTM type: {}", total);
    eprintln!("{}", "=".repeat(70));

    // Ensure output dir
    if let Some(dir) = output_dir {
        std::fs::create_dir_all(dir)?;
    }

    for &ntm_type in ntm_types {
        eprintln!("\n--- Calculating {} ---", ntm_type);
        let type_start = Instant::now();

        // Open output file (or /dev/null)
        let csv_path: PathBuf = if let Some(dir) = output_dir {
            dir.join(format!("acri_{}_{}.csv", ntm_type.to_lowercase(), ts))
        } else {
            PathBuf::from(format!("acri_{}.csv", ntm_type.to_lowercase()))
        };
        let file = std::fs::File::create(&csv_path)?;
        let mut writer = BufWriter::with_capacity(512 * 1024, file);
        writeln!(writer, "{}", AcriRow::csv_header())?;

        // Progress bar
        let pb = indicatif::ProgressBar::new(total as u64);
        pb.set_style(
            indicatif::ProgressStyle::default_bar()
                .template("[{elapsed_precise}] [{bar:50.cyan/blue}] {pos}/{len} ({per_sec}, ETA {eta})")
                .unwrap()
                .progress_chars("=> "),
        );

        let mut n_calculated: u64 = 0;
        let mut acri_sum = 0.0f64;
        let mut acri_min = f64::INFINITY;
        let mut acri_max = f64::NEG_INFINITY;
        let mut n_zero = 0u64;
        let mut n_one = 0u64;

        // Iterate without allocating a full combo vec
        for &exp in &combos.exporters {
            for &prod in &combos.products {
                for &yr in &combos.years {
                    let row = proc.calculate(exp, combos.importer, prod, yr, ntm_type);
                    row.write_csv(&mut writer, &proc.intern)?;

                    // Stats
                    acri_sum += row.acri;
                    if row.acri < acri_min { acri_min = row.acri; }
                    if row.acri > acri_max { acri_max = row.acri; }
                    if row.acri == 0.0 { n_zero += 1; }
                    if row.acri == 1.0 { n_one += 1; }
                    n_calculated += 1;

                    if n_calculated % batch_size as u64 == 0 {
                        pb.set_position(n_calculated);
                    }
                }
            }
        }
        pb.finish();
        writer.flush()?;

        let elapsed = type_start.elapsed();
        let speed = n_calculated as f64 / elapsed.as_secs_f64();
        let mean = if n_calculated > 0 { acri_sum / n_calculated as f64 } else { 0.0 };

        eprintln!("  {} results written → {}", n_calculated, csv_path.display());
        eprintln!("  Time: {:.1}s | Speed: {:.0} calc/s", elapsed.as_secs_f64(), speed);
        eprintln!("  Mean ACRI: {:.4} | Min: {:.4} | Max: {:.4}", mean, acri_min, acri_max);
        eprintln!("  ACRI=0: {} ({:.1}%) | ACRI=1: {} ({:.1}%)",
            n_zero, n_zero as f64 / n_calculated as f64 * 100.0,
            n_one, n_one as f64 / n_calculated as f64 * 100.0);
    }

    let total_elapsed = start.elapsed();
    let h = total_elapsed.as_secs() / 3600;
    let m = (total_elapsed.as_secs() % 3600) / 60;
    let s = total_elapsed.as_secs() % 60;
    eprintln!("\n{}", "=".repeat(70));
    eprintln!("PIPELINE COMPLETED — Total time: {:02}:{:02}:{:02}", h, m, s);
    eprintln!("{}", "=".repeat(70));

    Ok(())
}

// =============================================================================
// Legacy public re-exports for backward compat (main.rs)
// =============================================================================

pub use self::Combinations as CombinationGenerator2;
