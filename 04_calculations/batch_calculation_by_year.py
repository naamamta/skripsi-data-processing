import psycopg2
import sys

HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

TABLE = "data_lengkap_imp_val"
BATCH_SIZE = 100_000  # Process 100k rows per batch

print("=" * 70)
print(f"BATCH CALCULATION - cr_sps & cr_tbt (BY YEAR)")
print("=" * 70)

try:
    conn = psycopg2.connect(
        host=HOST, user=USER, password=PASSWORD, 
        dbname=DBNAME, port=PORT
    )
    cursor = conn.cursor()
    print("✓ Koneksi berhasil")
    
    # Set timeout
    cursor.execute("SET statement_timeout = '30min';")
    conn.commit()
    
    # ========== ADD COLUMNS IF NOT EXISTS ==========
    print(f"\n🔄 Menambahkan kolom cr_sps dan cr_tbt (jika belum ada)...")
    cursor.execute(f"""
    SELECT column_name FROM information_schema.columns 
    WHERE table_name = '{TABLE}' AND column_name = 'cr_sps';
    """)
    
    if not cursor.fetchone():
        cursor.execute(f"ALTER TABLE {TABLE} ADD COLUMN cr_sps NUMERIC;")
        cursor.execute(f"ALTER TABLE {TABLE} ADD COLUMN cr_tbt NUMERIC;")
        conn.commit()
        print("✓ Kolom cr_sps dan cr_tbt ditambahkan")
    else:
        print("✓ Kolom sudah ada")
    
    # ========== GET TOTAL ROWS ==========
    print(f"\n🔄 Menghitung total baris...")
    cursor.execute(f"SELECT COUNT(*) FROM {TABLE};")
    total_rows = cursor.fetchone()[0]
    print(f"✓ Total baris: {total_rows:,}")
    
    # ========== GET UNIQUE YEARS ==========
    print(f"\n🔄 Mengambil daftar tahun unik...")
    cursor.execute(f"""
    SELECT DISTINCT year 
    FROM {TABLE}
    WHERE year IS NOT NULL
    ORDER BY year;
    """)
    unique_years = [row[0] for row in cursor.fetchall()]
    print(f"✓ Total tahun: {len(unique_years)}")
    print(f"✓ Tahun: {unique_years}")
    
    # ========== PROCESS BY YEAR ==========
    total_processed = 0
    
    for year_num, year in enumerate(unique_years, 1):
        print(f"\n{'=' * 70}")
        print(f"[YEAR {year_num}/{len(unique_years)}] Processing year: {year}")
        print(f"{'=' * 70}")
        
        # Count rows for this year
        cursor.execute(f"""
        SELECT COUNT(DISTINCT (country, hs06, month))
        FROM {TABLE}
        WHERE year = %s;
        """, (year,))
        year_combinations = cursor.fetchone()[0]
        print(f"✓ Kombinasi (country, hs06, month) untuk tahun {year}: {year_combinations:,}")
        
        # ========== CREATE TABLE FOR THIS YEAR ==========
        print(f"\n🔄 Membuat table untuk kombinasi tahun {year}...")
        cursor.execute(f"DROP TABLE IF EXISTS year_combinations_{year} CASCADE;")
        cursor.execute(f"""
        CREATE TABLE year_combinations_{year} AS
        SELECT DISTINCT country, hs06, month,
               ROW_NUMBER() OVER (ORDER BY country, hs06, month) as row_num
        FROM {TABLE}
        WHERE year = %s;
        """, (year,))
        conn.commit()
        print(f"✓ Table year_combinations_{year} dibuat")
        
        # ========== PROCESS IN BATCHES ==========
        total_batches = (year_combinations + BATCH_SIZE - 1) // BATCH_SIZE
        print(f"\n🔄 Memproses {total_batches} batch untuk tahun {year}...")
        
        year_processed = 0
        
        for batch_num in range(1, total_batches + 1):
            start_row = (batch_num - 1) * BATCH_SIZE + 1
            end_row = batch_num * BATCH_SIZE
            
            print(f"  [Batch {batch_num}/{total_batches}] Rows {start_row:,} - {end_row:,}...", end=" ")
            
            update_sql = f"""
            WITH batch_keys AS (
                SELECT country, hs06, month
                FROM year_combinations_{year}
                WHERE row_num BETWEEN {start_row} AND {end_row}
            ),
            agg AS (
                SELECT
                    t.country,
                    t.hs06,
                    t.month,
                    SUM(t.nilai_impor_usd) AS total_val,
                    SUM(t.nilai_impor_usd * COALESCE(t.d_sps, 0)) AS sps_val,
                    SUM(t.nilai_impor_usd * COALESCE(t.d_tbt, 0)) AS tbt_val
                FROM {TABLE} t
                INNER JOIN batch_keys bk 
                    ON t.country = bk.country 
                    AND t.hs06 = bk.hs06
                    AND t.month = bk.month
                WHERE t.year = {year}
                GROUP BY t.country, t.hs06, t.month
            )
            UPDATE {TABLE} t
            SET
                cr_sps = agg.sps_val / NULLIF(agg.total_val, 0),
                cr_tbt = agg.tbt_val / NULLIF(agg.total_val, 0)
            FROM agg
            WHERE t.country = agg.country
              AND t.hs06 = agg.hs06
              AND t.year = {year}
              AND t.month = agg.month;
            """
            
            try:
                cursor.execute(update_sql)
                rows_affected = cursor.rowcount
                conn.commit()
                year_processed += rows_affected
                total_processed += rows_affected
                print(f"✓ {rows_affected:,} rows")
            except Exception as e:
                print(f"✗ Error: {e}")
                conn.rollback()
                raise
        
        # ========== DROP YEAR TABLE ==========
        cursor.execute(f"DROP TABLE IF EXISTS year_combinations_{year} CASCADE;")
        conn.commit()
        
        print(f"\n✅ Year {year} selesai | {year_processed:,} rows updated")
        print(f"📊 Total progress: {total_processed:,} / {total_rows:,} ({total_processed/total_rows*100:.1f}%)")
    
    # ========== VERIFY RESULTS ==========
    print(f"\n{'=' * 70}")
    print(f"🔄 Verifikasi hasil akhir...")
    cursor.execute(f"""
    SELECT 
        COUNT(*) as total,
        COUNT(cr_sps) as cr_sps_filled,
        COUNT(cr_tbt) as cr_tbt_filled,
        AVG(cr_sps) as avg_cr_sps,
        AVG(cr_tbt) as avg_cr_tbt,
        MIN(year) as min_year,
        MAX(year) as max_year
    FROM {TABLE};
    """)
    
    stats = cursor.fetchone()
    print(f"✓ Total rows: {stats[0]:,}")
    print(f"✓ cr_sps filled: {stats[1]:,} ({stats[1]/stats[0]*100:.1f}%)")
    print(f"✓ cr_tbt filled: {stats[2]:,} ({stats[2]/stats[0]*100:.1f}%)")
    print(f"✓ Avg cr_sps: {stats[3]:.6f}" if stats[3] else "✓ Avg cr_sps: NULL")
    print(f"✓ Avg cr_tbt: {stats[4]:.6f}" if stats[4] else "✓ Avg cr_tbt: NULL")
    print(f"✓ Year range: {stats[5]} - {stats[6]}")
    
    # ========== SUMMARY ==========
    print(f"\n{'=' * 70}")
    print(f"✅ SELESAI!")
    print(f"{'=' * 70}")
    print(f"📊 Summary:")
    print(f"   Total years:       {len(unique_years)}")
    print(f"   Years processed:   {unique_years}")
    print(f"   Total rows:        {total_rows:,}")
    print(f"   Rows processed:    {total_processed:,}")
    print(f"   Batch size:        {BATCH_SIZE:,}")
    print(f"{'=' * 70}")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    import traceback
    traceback.print_exc()
    conn.rollback()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()
