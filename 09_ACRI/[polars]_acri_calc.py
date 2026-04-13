#Note: ini cuman sebagai module aja, nanti jalanin di main file agar lebih versatile

import polars as pl # udah coba pakai pandas, tapi memory-nya kebesaran buat iterasi row-by-row. I gave up, polars lebih efisien di kasus ini,-- karena dia pcolumns-based dan vectorized
import numpy as np
from typing import Dict, List, Optional
from pathlib import Path
from datetime import datetime
import logging
import time

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class ACRIProcessor:
    def __init__(self, data_path: str, ntm_variable: str = 'ntm_FullCov_nonH'):  #ntms indicatornya aakai yang ini, k--karena yang ini lebih komperehensif. Bisa juga pakai yang horoizontal sih sebenarnya
        """
        Initialize ACRI Processor

        Parameters:
        -----------
        data_path : str
            Path ke file data (.dta, .csv, atau .parquet)
        ntm_variable : str
            Nama variabel count NTM yang akan digunakan
        """
        logger.info("=" * 80)
        logger.info("ACRI PROCESSOR INITIALIZATION (Polars)")
        logger.info("=" * 80)

        self.data_path = Path(data_path)
        self.ntm_var = ntm_variable
        self.data: pl.DataFrame = None
        self.ntm_groups = self._get_ntm_groups()

        # Pre-computed lookup: group list per ntm_type
        self._group_lists = {
            'SPS': sorted(g for g in self.ntm_groups if g.startswith('A')),
            'TBT': sorted(g for g in self.ntm_groups if g.startswith('B')),
            'all': sorted(self.ntm_groups.keys()),
        }

        self._load_data()
        self._validate_data()
        self._standardize_data()

        # Pre-aggregate data per group untuk menghindari repeated filtering
        self._precompute_grouped_data()

        logger.info("✓ ACRI Processor ready (Polars)")
        logger.info("=" * 80 + "\n")

    # ------------------------------------------------------------------
    # DATA LOADING & VALIDATION
    # ------------------------------------------------------------------

    def _load_data(self):
        """Load data dari berbagai format menggunakan Polars"""
        logger.info(f"Loading data from: {self.data_path}")
        ext = self.data_path.suffix.lower()

        try:# note: sebeanrany filenya pakai stata sih, tapi ngga mau ribet aja kalau semisal nanti pakai csv atau parquet kedepannya. WHo knows kan?
            if ext == '.dta':
                import pandas as pd
                # Polars tidak bisa baca .dta langsung, gunakan pandas lalu convert
                pdf = pd.read_stata(self.data_path)
                self.data = pl.from_pandas(pdf)
                del pdf  # free memory segera
                logger.info("✓ Loaded Stata file (via pandas, lalu freed)")
            elif ext == '.csv':
                self.data = pl.read_csv(self.data_path)
                logger.info("✓ Loaded CSV file")
            elif ext == '.parquet':
                self.data = pl.read_parquet(self.data_path)
                logger.info("✓ Loaded Parquet file")
            else:
                raise ValueError(f"Unsupported file format: {ext}")

            logger.info(f"  - Shape: {self.data.shape}")
            logger.info(f"  - Memory: ~{self.data.estimated_size() / 1024**2:.1f} MB")

        except Exception as e:
            logger.error(f"✗ Failed to load data: {e}")
            raise

    def _validate_data(self):
        """Validasi data memiliki kolom yang diperlukan"""
        logger.info("Validating data structure...")
        required = ['Year', 'Reporter', 'Partner', 'HSCode', 'NTMCode', self.ntm_var]
        missing = [c for c in required if c not in self.data.columns]
        if missing:
            logger.error(f"✗ Missing required columns: {missing}")
            logger.info(f"Available columns: {self.data.columns}")
            raise ValueError(f"Missing required columns: {missing}")
        logger.info("✓ All required columns present")

        null_counts = self.data.select(
            [pl.col(c).null_count().alias(c) for c in required]
        ).row(0, named=True)
        for col, cnt in null_counts.items():
            if cnt > 0:
                logger.warning(f"  - {col}: {cnt} nulls ({cnt / self.data.height * 100:.2f}%)")

    def _standardize_data(self):
        """Standardisasi format data menggunakan Polars expressions"""
        logger.info("Standardizing data...")

        self.data = self.data.with_columns(
            pl.col('HSCode').cast(pl.Utf8).str.zfill(6).alias('HSCode'),
            pl.col(self.ntm_var).fill_null(0).alias(self.ntm_var),
            pl.col('Year').cast(pl.Int32).alias('Year'),
            pl.col('Reporter').cast(pl.Utf8).alias('Reporter'),
            pl.col('Partner').cast(pl.Utf8).alias('Partner'),
            pl.col('NTMCode').cast(pl.Utf8).alias('NTMCode'),
        )

        # Tambahkan kolom NTM_Group (2 karakter pertama dari NTMCode)
        self.data = self.data.with_columns(
            pl.col('NTMCode').str.slice(0, 2).alias('NTM_Group')
        )

        logger.info("✓ Data standardized")

    # ------------------------------------------------------------------
    # PRE-COMPUTATION (kunci efisiensi)
    # ------------------------------------------------------------------

    def _precompute_grouped_data(self):
        """
        Pre-aggregate NTM counts per (Reporter, Partner, HSCode, Year, NTM_Group).
        Ini menghindari repeated filtering di setiap calculate_acri call.
        """
        logger.info("Pre-computing grouped NTM data...")
        t0 = time.time()

        self._grouped = (
            self.data
            .group_by(['Reporter', 'Partner', 'HSCode', 'Year', 'NTM_Group'])
            .agg(pl.col(self.ntm_var).sum().alias('ntm_count'))
        )

        # Juga buat versi tanpa partner filter (gabungkan semua partner)
        # Ini untuk domestic vector ketika partner = None (World + semua)
        self._grouped_all_partners = (
            self.data
            .group_by(['Reporter', 'HSCode', 'Year', 'NTM_Group'])
            .agg(pl.col(self.ntm_var).sum().alias('ntm_count'))
        )

        elapsed = time.time() - t0
        logger.info(f"✓ Pre-computation done in {elapsed:.2f}s")
        logger.info(f"  - Grouped data: {self._grouped.height:,} rows "
                     f"(~{self._grouped.estimated_size() / 1024**2:.1f} MB)")
        logger.info(f"  - Grouped (all partners): {self._grouped_all_partners.height:,} rows")

    # ------------------------------------------------------------------
    # NTM GROUP DEFINITIONS
    # ------------------------------------------------------------------

    @staticmethod
    def _get_ntm_groups() -> Dict[str, List[str]]:
        """NTM groups based on MAST classification"""
        return {
            'A1': ['A13', 'A14', 'A15', 'A19'],
            'A2': ['A21', 'A22', 'A29'],
            'A3': ['A31', 'A32', 'A33', 'A39'],
            'A4': ['A41', 'A42', 'A49'],
            'A5': ['A51', 'A52', 'A53', 'A59'],
            'A6': ['A61', 'A62', 'A63', 'A64', 'A69'],
            'A8': ['A81', 'A82', 'A83', 'A84', 'A851', 'A852', 'A853', 'A859', 'A86', 'A89'],
            'A9': ['A9'],
            'B1': ['B14', 'B15', 'B19'],
            'B2': ['B21', 'B22', 'B29'],
            'B3': ['B31', 'B32', 'B33', 'B39'],
            'B4': ['B41', 'B42', 'B49'],
            'B6': ['B6'],
            'B7': ['B7'],
            'B8': ['B81', 'B82', 'B83', 'B84', 'B851', 'B852', 'B853', 'B859', 'B89'],
            'B9': ['B9'],
        }

    def _get_group_list(self, ntm_type: str) -> List[str]:
        return self._group_lists.get(ntm_type, self._group_lists['all'])

    # ------------------------------------------------------------------
    # REGULATORY VECTOR (vectorized)
    # ------------------------------------------------------------------

    def _get_vector_from_grouped(
        self,
        reporter: str,
        product: str,
        year: int,
        partner: Optional[str],
        ntm_type: str,
    ) -> np.ndarray:
        """
        Ambil regulatory vector dari pre-computed grouped data.
        Jauh lebih cepat dari filtering data mentah setiap kali.
        """
        groups = self._get_group_list(ntm_type)
        n_groups = len(groups)

        if partner is None:
            # Domestic: gabungkan semua partner
            filtered = self._grouped_all_partners.filter(
                (pl.col('Reporter') == reporter)
                & (pl.col('HSCode') == product)
                & (pl.col('Year') == year)
            )
        else:
            # Foreign: partner spesifik + World
            filtered = self._grouped.filter(
                (pl.col('Reporter') == reporter)
                & (pl.col('HSCode') == product)
                & (pl.col('Year') == year)
                & (pl.col('Partner').is_in([partner, 'World', 'WLD']))
            )
            # Aggregate across partners (World + specific)
            filtered = filtered.group_by('NTM_Group').agg(
                pl.col('ntm_count').sum()
            )

        if filtered.height == 0:
            return np.zeros(n_groups)

        # Filter by NTM type
        if ntm_type == 'SPS':
            filtered = filtered.filter(pl.col('NTM_Group').str.starts_with('A'))
        elif ntm_type == 'TBT':
            filtered = filtered.filter(pl.col('NTM_Group').str.starts_with('B'))

        # Build vector
        vector = np.zeros(n_groups)
        lookup = dict(zip(
            filtered['NTM_Group'].to_list(),
            filtered['ntm_count'].to_list()
        ))
        for idx, grp in enumerate(groups):
            vector[idx] = lookup.get(grp, 0.0)

        return vector

    # ------------------------------------------------------------------
    # COSINE SIMILARITY
    # ------------------------------------------------------------------

    @staticmethod
    def compute_cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
        norm_a = np.linalg.norm(vec_a)
        norm_b = np.linalg.norm(vec_b)
        if norm_a == 0 and norm_b == 0:
            return 1.0
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.clip(np.dot(vec_a, vec_b) / (norm_a * norm_b), 0.0, 1.0))

    # ------------------------------------------------------------------
    # SINGLE ACRI CALCULATION
    # ------------------------------------------------------------------

    def calculate_acri(
        self,
        exporter: str,
        importer: str,
        product: str,
        year: int,
        ntm_type: str = 'all',
    ) -> Dict:
        """
        Calculate ACRI untuk single combination.
        Thi et al. (2023):
            D_ipt  = domestic regulatory vector exporter
            F_ijpt = foreign regulatory vector importer→exporter
            T_ijpt = D + F
            ACRI   = 1 - cos(D, T)
        """
        D = self._get_vector_from_grouped(exporter, product, year, None, ntm_type)
        F = self._get_vector_from_grouped(importer, product, year, exporter, ntm_type)
        T = D + F

        cos_theta = self.compute_cosine_similarity(D, T)
        acri = 1.0 - cos_theta

        return {
            'exporter': exporter,
            'importer': importer,
            'product': product,
            'year': year,
            'ntm_type': ntm_type,
            'acri': acri,
            'cos_theta': cos_theta,
            'D_norm': float(np.linalg.norm(D)),
            'F_norm': float(np.linalg.norm(F)),
            'T_norm': float(np.linalg.norm(T)),
            'D_sum': float(np.sum(D)),
            'F_sum': float(np.sum(F)),
            'T_sum': float(np.sum(T)),
            'D_max': float(np.max(D)),
            'F_max': float(np.max(F)),
            'D_nonzero': int(np.count_nonzero(D)),
            'F_nonzero': int(np.count_nonzero(F)),
        }

    # ------------------------------------------------------------------
    # BATCH ACRI CALCULATION (chunked, memory-safe, resumable)
    # ------------------------------------------------------------------

    def calculate_acri_batch(
        self,
        combinations: pl.DataFrame,
        ntm_type: str = 'all',
        verbose: bool = True,
        batch_size: int = 5_000, # biar ngaga kebanyakan, 5k is okay
        output_path: Optional[str] = None,
    ) -> pl.DataFrame:
        """
        Calculate ACRI in memory-safe batches.

        Proses kombinasi dalam chunk *batch_size* baris. Setiap chunk:
          1. Dihitung
          2. Langsung ditulis ke parquet sementara (jika output_path diberikan)
          3. Di-free dari memory

        kalau semisalkan output_path diberikan dan sudah ada batch files dari run
        sebelumnya yang crash, kalkulasi akan di-*resume* dari batch
        terakhir yang sudah selesai. THis is why jugga kita siapkan batch files-nya di folder temporer

        Parameters
        ----------
        combinations : pl.DataFrame
            Harus punya kolom: exporter, importer, product, year
        ntm_type : str
            'SPS', 'TBT', atau 'all'
        verbose : bool
            Tampilkan progress
        batch_size : int
            Jumlah kombinasi per batch (default 5000).
            Semakin kecil → semakin hemat memory tapi sedikit lebih lambat.
        output_path : str | None
            Jika diberikan, setiap batch langsung ditulis ke
            ``{output_path}/batch_{ntm_type}_{batch_idx:05d}.parquet``.
            Setelah selesai, semua batch digabung ke satu file final.

        Returns
        -------
        pl.DataFrame
            Hasil ACRI seluruh kombinasi.
        """
        logger.info(f"\n{'=' * 80}")
        logger.info(f"BATCH ACRI CALCULATION (chunked) - {ntm_type}")
        logger.info(f"{'=' * 80}")

        total = combinations.height
        n_batches = (total + batch_size - 1) // batch_size
        logger.info(f"Total combinations : {total:,}")
        logger.info(f"Batch size         : {batch_size:,}")
        logger.info(f"Number of batches  : {n_batches:,}")

        # --- Setup output directory for incremental saves ----------------
        batch_dir: Optional[Path] = None
        start_batch = 0

        if output_path:
            batch_dir = Path(output_path) / f"_batches_{ntm_type.lower()}"
            batch_dir.mkdir(parents=True, exist_ok=True)

            # Resume: cek batch yang sudah selesai
            existing = sorted(batch_dir.glob(f"batch_*.parquet"))
            if existing:
                start_batch = len(existing)
                done_rows = start_batch * batch_size
                logger.info(f"⏩ Resuming from batch {start_batch} "
                             f"({done_rows:,} combinations already done)")

        # --- Main loop ---------------------------------------------------
        all_batch_files: List[Path] = []
        collected_results: List[pl.DataFrame] = []

        start_time = time.time()
        completed = start_batch * batch_size  # rows already done

        for batch_idx in range(start_batch, n_batches):
            row_start = batch_idx * batch_size
            row_end = min(row_start + batch_size, total)
            chunk = combinations.slice(row_start, row_end - row_start)

            chunk_results = []
            for i in range(chunk.height):
                row = chunk.row(i, named=True)
                try:
                    result = self.calculate_acri(
                        exporter=row['exporter'],
                        importer=row['importer'],
                        product=row['product'],
                        year=row['year'],
                        ntm_type=ntm_type,
                    )
                    chunk_results.append(result)
                except Exception as e:
                    if verbose:
                        logger.warning(f"  Error batch {batch_idx} row {i}: {e}")

            completed += chunk.height

            if not chunk_results:
                continue

            batch_df = pl.DataFrame(chunk_results)

            # Simpan batch ke disk jika output_path tersedia
            if batch_dir:
                batch_file = batch_dir / f"batch_{batch_idx:05d}.parquet"
                batch_df.write_parquet(batch_file)
                all_batch_files.append(batch_file)
            else:
                collected_results.append(batch_df)

            # Progress report
            if verbose:
                elapsed = time.time() - start_time
                calcs_this_session = completed - (start_batch * batch_size)
                if calcs_this_session > 0:
                    avg = elapsed / calcs_this_session
                    remaining = total - completed
                    eta = avg * remaining
                    h, m, s = int(eta // 3600), int((eta % 3600) // 60), int(eta % 60)
                    speed = calcs_this_session / elapsed if elapsed > 0 else 0
                    logger.info(
                        f"  Batch {batch_idx + 1}/{n_batches} done | "
                        f"{completed:,}/{total:,} ({completed / total * 100:.1f}%) | "
                        f"Speed: {speed:.1f} calc/s | ETA: {h:02d}:{m:02d}:{s:02d}"
                    )

            # Free memory
            del batch_df, chunk_results

        # --- Merge semua batch -------------------------------------------
        total_time = time.time() - start_time
        h, m, s = int(total_time // 3600), int((total_time % 3600) // 60), int(total_time % 60)

        logger.info(f"\n✓ All batches completed")
        logger.info(f"✓ Total time: {h:02d}:{m:02d}:{s:02d}")

        if batch_dir:
            # Baca semua batch files dari disk (termasuk dari resume)
            all_files = sorted(batch_dir.glob("batch_*.parquet"))
            logger.info(f"✓ Merging {len(all_files)} batch files...")

            if not all_files:
                return pl.DataFrame()

            # Scan lazy lalu collect — memory efficient
            final_df = pl.concat(
                [pl.read_parquet(f) for f in all_files]
            )
        else:
            if not collected_results:
                return pl.DataFrame()
            final_df = pl.concat(collected_results)

        logger.info(f"✓ Final result: {final_df.height:,} rows")
        if total_time > 0:
            logger.info(f"✓ Overall speed: {final_df.height / total_time:.2f} calc/s")
        logger.info(f"{'=' * 80}\n")

        return final_df

    # ------------------------------------------------------------------
    # GENERATE COMBINATIONS
    # ------------------------------------------------------------------

    def generate_combinations(
        self,
        importer: Optional[str] = None,
        exporters: Optional[List[str]] = None,
        products: Optional[List[str]] = None,
        years: Optional[List[int]] = None,
    ) -> pl.DataFrame:
        """
        Generate all combinations menggunakan Polars cross join.
        Jauh lebih hemat memory dari list-of-dicts.
        """
        logger.info(f"\n{'=' * 80}")
        logger.info("GENERATING COMBINATIONS")
        logger.info(f"{'=' * 80}")

        if importer is None:
            importer = self.data.select('Reporter').row(0)[0]
            logger.info(f"Auto-detected importer: {importer}")
        else:
            logger.info(f"Importer: {importer}")

        if exporters is None:
            importer_data = self.data.filter(pl.col('Reporter') == importer)
            exporters = (
                importer_data.select('Partner').unique()
                .filter(~pl.col('Partner').is_in(['World', 'WLD', importer]))
                ['Partner'].to_list()
            )
            logger.info(f"Auto-detected exporters: {len(exporters)} countries")
        else:
            logger.info(f"Exporters: {len(exporters)} countries")

        if products is None:
            products = self.data.select('HSCode').unique()['HSCode'].to_list()
            logger.info(f"Auto-detected products: {len(products)} HS codes")
        else:
            logger.info(f"Products: {len(products)} HS codes")

        if years is None:
            years = sorted(self.data.select('Year').unique()['Year'].to_list())
            logger.info(f"Auto-detected years: {years}")
        else:
            logger.info(f"Years: {years}")

        # Cross join menggunakan Polars (sangat memory efficient)
        df_exp = pl.DataFrame({'exporter': exporters})
        df_prod = pl.DataFrame({'product': [str(p) for p in products]})
        df_yr = pl.DataFrame({'year': years})

        combinations = (
            df_exp.join(df_prod, how='cross')
                  .join(df_yr, how='cross')
                  .with_columns(pl.lit(importer).alias('importer'))
        )

        logger.info(f"✓ Generated {combinations.height:,} combinations "
                     f"(~{combinations.estimated_size() / 1024**2:.1f} MB)")
        logger.info(f"{'=' * 80}\n")

        return combinations

    # ------------------------------------------------------------------
    # FULL PIPELINE
    # ------------------------------------------------------------------

    def calculate_acri_full(
        self,
        importer: Optional[str] = None,
        exporters: Optional[List[str]] = None,
        products: Optional[List[str]] = None,
        years: Optional[List[int]] = None,
        ntm_types: List[str] = ['SPS', 'TBT'],
        output_path: Optional[str] = None,
        batch_size: int = 5_000,
        cleanup_batches: bool = True,
    ) -> Dict[str, pl.DataFrame]:
        """
        Full ACRI calculation pipeline.

        Parameters
        ----------
        batch_size : int
            Jumlah kombinasi per batch (default 5000).
        cleanup_batches : bool
            Jika True, hapus folder batch sementara setelah merge selesai.
        """
        logger.info(f"\n{'=' * 80}")
        logger.info("FULL ACRI CALCULATION PIPELINE (Polars - Batched)")
        logger.info(f"{'=' * 80}")

        pipeline_start = time.time()
        start_ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        logger.info(f"Start time : {start_ts}")
        logger.info(f"Batch size : {batch_size:,}\n")

        combinations = self.generate_combinations(
            importer=importer,
            exporters=exporters,
            products=products,
            years=years,
        )

        results: Dict[str, pl.DataFrame] = {}
        for nt in ntm_types:
            logger.info(f"\nCalculating ACRI for {nt}...")
            df_result = self.calculate_acri_batch(
                combinations,
                ntm_type=nt,
                verbose=True,
                batch_size=batch_size,
                output_path=output_path,
            )
            results[nt] = df_result

            if df_result.height > 0:
                acri_col = df_result['acri']
                logger.info(f"\n{nt} Statistics:")
                logger.info(f"  Mean:   {acri_col.mean():.4f}")
                logger.info(f"  Median: {acri_col.median():.4f}")
                logger.info(f"  Std:    {acri_col.std():.4f}")
                logger.info(f"  Min:    {acri_col.min():.4f}")
                logger.info(f"  Max:    {acri_col.max():.4f}")
                n_zero = (acri_col == 0).sum()
                n_one = (acri_col == 1).sum()
                logger.info(f"  ACRI=0: {n_zero} ({n_zero / df_result.height * 100:.1f}%)")
                logger.info(f"  ACRI=1: {n_one} ({n_one / df_result.height * 100:.1f}%)")

        # Save final results
        if output_path:
            out_dir = Path(output_path)
            out_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime('%Y%m%d_%H%M%S')

            for nt, df in results.items():
                if df.height == 0:
                    continue
                csv_path = out_dir / f"acri_{nt.lower()}_{ts}.csv"
                df.write_csv(csv_path)
                logger.info(f"\n✓ Saved {nt} → {csv_path}")

                parquet_path = out_dir / f"acri_{nt.lower()}_{ts}.parquet"
                df.write_parquet(parquet_path)
                logger.info(f"✓ Saved {nt} → {parquet_path}")

            # Combined
            non_empty = [
                df.with_columns(pl.lit(nt).alias('measure_type'))
                for nt, df in results.items() if df.height > 0
            ]
            if non_empty:
                combined = pl.concat(non_empty)
                combined.write_csv(out_dir / f"acri_all_{ts}.csv")
                combined.write_parquet(out_dir / f"acri_all_{ts}.parquet")
                logger.info(f"✓ Saved combined results")

            # Cleanup batch directories
            if cleanup_batches:
                import shutil
                for nt in ntm_types:
                    batch_dir = out_dir / f"_batches_{nt.lower()}"
                    if batch_dir.exists():
                        shutil.rmtree(batch_dir)
                        logger.info(f"✓ Cleaned up batch dir: {batch_dir}")

        total_time = time.time() - pipeline_start
        h, m, s = int(total_time // 3600), int((total_time % 3600) // 60), int(total_time % 60)

        logger.info(f"\n{'=' * 80}")
        logger.info("PIPELINE COMPLETED")
        logger.info(f"Start:  {start_ts}")
        logger.info(f"End:    {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"Total:  {h:02d}:{m:02d}:{s:02d}")
        logger.info(f"{'=' * 80}\n")

        return results

    # ------------------------------------------------------------------
    # UTILITIES
    # ------------------------------------------------------------------

    def estimate_execution_time(self, n_combinations: int, sample_size: int = 10) -> Dict:
        """Estimate execution time by running sample calculations"""
        logger.info(f"\n{'=' * 80}")
        logger.info("ESTIMATING EXECUTION TIME")
        logger.info(f"{'=' * 80}")

        exporters = self.data.select('Partner').unique().head(3)['Partner'].to_list()
        products = self.data.select('HSCode').unique().head(3)['HSCode'].to_list()
        yr = self.data.select('Year').row(0)[0]
        imp = self.data.select('Reporter').row(0)[0]

        times = []
        for i in range(sample_size):
            exp = exporters[i % len(exporters)]
            prod = products[i % len(products)]
            try:
                t0 = time.time()
                _ = self.calculate_acri(exp, imp, prod, yr)
                times.append(time.time() - t0)
            except Exception:
                continue

        if not times:
            logger.warning("Could not estimate – no successful sample calculations")
            return {'time_per_calc': 0, 'estimated_total_seconds': 0}

        avg = np.mean(times)
        total_sec = avg * n_combinations
        h, m, s = int(total_sec // 3600), int((total_sec % 3600) // 60), int(total_sec % 60)

        logger.info(f"  Avg per calc: {avg * 1000:.2f} ms")
        logger.info(f"  Total est.: {h}h {m}m {s}s for {n_combinations:,} combinations")
        if h > 0:
            logger.info("  ⚠️  Long run – consider filtering data")
        logger.info(f"{'=' * 80}\n")

        return {
            'time_per_calc': avg,
            'estimated_total_seconds': total_sec,
            'estimated_hours': h,
            'estimated_minutes': m,
            'estimated_seconds': s,
        }

    def get_data_summary(self) -> Dict:
        return {
            'total_observations': self.data.height,
            'reporters': sorted(self.data.select('Reporter').unique()['Reporter'].to_list()),
            'n_reporters': self.data.select('Reporter').unique().height,
            'partners': sorted(self.data.select('Partner').unique()['Partner'].to_list()),
            'n_partners': self.data.select('Partner').unique().height,
            'years': sorted(self.data.select('Year').unique()['Year'].to_list()),
            'n_products': self.data.select('HSCode').unique().height,
            'ntm_codes': sorted(self.data.select('NTMCode').unique()['NTMCode'].to_list()),
            'n_ntm_codes': self.data.select('NTMCode').unique().height,
        }

    def print_data_summary(self):
        s = self.get_data_summary()
        logger.info("\n" + "=" * 80)
        logger.info("DATA SUMMARY")
        logger.info("=" * 80)
        logger.info(f"Total Observations: {s['total_observations']:,}")
        logger.info(f"\nReporters ({s['n_reporters']}): {', '.join(s['reporters'][:10])}")
        if s['n_reporters'] > 10:
            logger.info(f"  ... and {s['n_reporters'] - 10} more")
        logger.info(f"\nPartners ({s['n_partners']}): {', '.join(s['partners'][:10])}")
        if s['n_partners'] > 10:
            logger.info(f"  ... and {s['n_partners'] - 10} more")
        logger.info(f"\nYears: {s['years']}")
        logger.info(f"Products (HS6): {s['n_products']:,}")
        logger.info(f"NTM Codes: {s['n_ntm_codes']}")
        logger.info("=" * 80 + "\n")

    def get_summary_statistics(self, acri_results: pl.DataFrame) -> pl.DataFrame:
        acri = acri_results['acri']
        return pl.DataFrame({
            'count': [acri_results.height],
            'mean': [acri.mean()],
            'std': [acri.std()],
            'min': [acri.min()],
            'q25': [acri.quantile(0.25)],
            'median': [acri.median()],
            'q75': [acri.quantile(0.75)],
            'max': [acri.max()],
            'n_zero': [(acri == 0).sum()],
            'n_one': [(acri == 1).sum()],
            'pct_zero': [(acri == 0).sum() / acri_results.height * 100],
            'pct_one': [(acri == 1).sum() / acri_results.height * 100],
        })


def main():
    """Main execution function"""
    print("\n" + "=" * 80)
    print("ACRI CALCULATION - POLARS VERSION (BATCHED)")
    print("=" * 80 + "\n")

    DATA_PATH = r"D:\LULUS UI\dataset\regulasi dan Ntms\TRAINS ntms\import_sliced_indo_agri.dta"
    OUTPUT_PATH = r"D:\LULUS UI\codes\estimasi kualitas\04_calculations\ACRI\results"
    NTM_VARIABLE = 'ntm_FullCov_nonH'
    BATCH_SIZE = 5_000  # sesuaikan: kecil → hemat RAM, besar → lebih cepat

    processor = ACRIProcessor(data_path=DATA_PATH, ntm_variable=NTM_VARIABLE)
    processor.print_data_summary()

    results = processor.calculate_acri_full(
        importer=None,
        exporters=None,
        products=None,
        years=None,
        ntm_types=['SPS', 'TBT'],
        output_path=OUTPUT_PATH,
        batch_size=BATCH_SIZE,
    )

    print("\n" + "=" * 80)
    print("EXECUTION COMPLETED SUCCESSFULLY (Polars - Batched)")
    print("=" * 80 + "\n")

    return results


if __name__ == "__main__":
    results = main()
