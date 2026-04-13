import psycopg2
from psycopg2.extras import execute_batch
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Koneksi database
conn = psycopg2.connect(
    host=os.getenv('DB_HOST'),
    database=os.getenv('DB_DATABASE'),
    user=os.getenv('DB_USER'),
    password=os.getenv('DB_PASSWORD'),
    port=os.getenv('DB_PORT')
)
conn.autocommit = False
cursor = conn.cursor()

try:
    print("=" * 70)
    print("CALCULATE CR - ALL YEARS (2014-2024)")
    print("AGGREGATION ORDER: country → hs06 → year → month")
    print("=" * 70)
    
    # Step 0: Drop existing cr_sps and cr_tbt columns if they exist
    print("\n🔄 Checking and dropping existing CR columns...")
    cursor.execute("""
        ALTER TABLE data_unique_exim 
        DROP COLUMN IF EXISTS cr_sps,
        DROP COLUMN IF EXISTS cr_tbt;
    """)
    conn.commit()
    print("✓ Old CR columns dropped (if existed)")
    
    # Step 0.1: Add new cr_sps and cr_tbt columns
    print("\n🔄 Creating new CR columns...")
    cursor.execute("""
        ALTER TABLE data_unique_exim 
        ADD COLUMN cr_sps NUMERIC(10, 4),
        ADD COLUMN cr_tbt NUMERIC(10, 4);
    """)
    conn.commit()
    print("✓ New CR columns created")
    
    # List of years
    years_list = [2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024]
    print(f"\n✓ Processing years: {years_list}")
    print(f"✓ Total years: {len(years_list)}")
    
    total_all_years = 0
    
    for year_num, year in enumerate(years_list, 1):
        print("\n" + "=" * 70)
        print(f"[Year {year_num}/{len(years_list)}] Processing year: {year}")
        print("=" * 70)
        
        # Step 1: Hitung semua nilai CR dan simpan dalam temp table
        print(f"\n🔄 Menghitung CR untuk tahun {year}...")
        cursor.execute("""
            DROP TABLE IF EXISTS temp_cr_values;
            
            CREATE TEMP TABLE temp_cr_values AS
            WITH agg AS (
                SELECT
                    country,
                    hs06,
                    year,
                    month,
                    SUM(nilai_impor_usd) AS total_val,
                    SUM(nilai_impor_usd * COALESCE(d_sps, 0)) AS sps_val,
                    SUM(nilai_impor_usd * COALESCE(d_tbt, 0)) AS tbt_val
                FROM data_unique_exim
                WHERE year = %s
                GROUP BY country, hs06, year, month
            )
            SELECT
                country,
                hs06,
                year,
                month,
                CASE 
                    WHEN total_val <> 0 
                    THEN 100.0 * sps_val / total_val 
                    ELSE 0 
                END AS cr_sps,
                CASE 
                    WHEN total_val <> 0 
                    THEN 100.0 * tbt_val / total_val 
                    ELSE 0 
                END AS cr_tbt
            FROM agg;
            
            CREATE INDEX idx_temp_cr ON temp_cr_values(country, hs06, year, month);
        """, (year,))
        conn.commit()
        print(f"✓ Temp table created for year {year}")
        
        # Step 2: Hitung total rows yang perlu diupdate
        cursor.execute("""
            SELECT COUNT(*) 
            FROM data_unique_exim t
            WHERE year = %s
              AND EXISTS (
                SELECT 1 FROM temp_cr_values cr
                WHERE t.country = cr.country
                  AND t.hs06 = cr.hs06
                  AND t.year = cr.year
                  AND t.month = cr.month
            )
        """, (year,))
        total_rows = cursor.fetchone()[0]
        print(f"✓ Total rows to update: {total_rows:,}")
        
        # Step 3: Update dalam batch 100k
        batch_size = 100000
        offset = 0
        batch_num = 1
        year_updated = 0
        
        while True:
            print(f"  Batch {batch_num} (offset: {offset:,})...")
            
            cursor.execute("""
                WITH batch_rows AS (
                    SELECT t.ctid, cr.cr_sps, cr.cr_tbt
                    FROM data_unique_exim t
                    INNER JOIN temp_cr_values cr
                        ON t.country = cr.country
                       AND t.hs06 = cr.hs06
                       AND t.year = cr.year
                       AND t.month = cr.month
                    WHERE t.year = %s
                    ORDER BY t.ctid
                    LIMIT %s OFFSET %s
                )
                UPDATE data_unique_exim t
                SET cr_sps = b.cr_sps,
                    cr_tbt = b.cr_tbt
                FROM batch_rows b
                WHERE t.ctid = b.ctid
            """, (year, batch_size, offset))
            
            rows_updated = cursor.rowcount
            conn.commit()
            
            year_updated += rows_updated
            print(f"  ✓ Batch {batch_num}: {rows_updated:,} rows updated")
            print(f"  📊 Year progress: {year_updated:,} / {total_rows:,}")
            
            if rows_updated == 0 or rows_updated < batch_size:
                break
                
            offset += batch_size
            batch_num += 1
        
        total_all_years += year_updated
        print(f"\n✅ Year {year} complete: {year_updated:,} rows updated")
        print(f"📊 Total progress: {total_all_years:,} rows")
        
        # Cleanup temp table
        cursor.execute("DROP TABLE IF EXISTS temp_cr_values;")
        conn.commit()
    
    print("\n" + "=" * 70)
    print("✅ ALL YEARS COMPLETE!")
    print("=" * 70)
    print(f"📊 Summary:")
    print(f"   Total years:       {len(years_list)}")
    print(f"   Total rows updated: {total_all_years:,}")
    print("=" * 70)

except Exception as e:
    conn.rollback()
    print(f"Error: {e}")
    raise

finally:
    cursor.close()
    conn.close()
