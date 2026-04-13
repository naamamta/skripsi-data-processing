// =============================================================================
// ACRI Calculator — CLI Entry Point (v2)
// =============================================================================

use acri_calculator::{AcriProcessor, Combinations, run_pipeline};
use anyhow::Result;
use clap::Parser;
use std::path::PathBuf;

/// ACRI Calculator — Applied Composite Regulatory Index (Thi et al., 2023)
#[derive(Parser, Debug)]
#[command(author, version, about, long_about = None)]
struct Args {
    /// Path to input data file (.parquet or .csv)
    #[arg(short, long)]
    data_path: PathBuf,

    /// Path to output directory
    #[arg(short, long)]
    output_path: Option<PathBuf>,

    /// NTM types to calculate (default: SPS,TBT)
    #[arg(short = 't', long, value_delimiter = ',')]
    ntm_types: Option<Vec<String>>,

    /// Batch size for progress updates (default: 5000)
    #[arg(short = 'b', long, default_value_t = 5000)]
    batch_size: usize,

    /// Only show combination counts, don't calculate
    #[arg(long)]
    dry_run: bool,

    /// Print data summary and exit
    #[arg(long)]
    summary_only: bool,
}

fn main() -> Result<()> {
    let args = Args::parse();

    // Validate input
    if !args.data_path.exists() {
        anyhow::bail!("Data file not found: {}", args.data_path.display());
    }

    // Summary only
    if args.summary_only {
        let proc = AcriProcessor::new(&args.data_path, None)?;
        eprintln!("Reporters: {} | Partners: {} | Products: {} | Years: {:?} | Records: {}",
            proc.reporters.len(), proc.partners.len(), proc.products.len(),
            proc.years, proc.n_records);
        return Ok(());
    }

    // Dry run
    if args.dry_run {
        let proc = AcriProcessor::new(&args.data_path, None)?;
        let combos = Combinations::from_processor(&proc);
        let ntm_types = args.ntm_types.unwrap_or_else(|| vec!["SPS".into(), "TBT".into()]);
        eprintln!("\nDRY RUN");
        eprintln!("  Combinations per type: {}", combos.total());
        eprintln!("  NTM types: {:?}", ntm_types);
        eprintln!("  Total calculations: {}", combos.total() * ntm_types.len());
        return Ok(());
    }

    // Full pipeline
    let ntm_types = args.ntm_types.unwrap_or_else(|| vec!["SPS".into(), "TBT".into()]);
    let type_refs: Vec<&str> = ntm_types.iter().map(|s| s.as_str()).collect();

    run_pipeline(
        &args.data_path,
        args.output_path.as_deref(),
        &type_refs,
        args.batch_size,
    )?;

    Ok(())
}
