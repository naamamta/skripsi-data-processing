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
    print("CALCULATE YEARLY CR AVERAGE - ALL YEARS (2014-2024)")
    print("=" * 70)
    
    # Step 0: Drop existing cr_sps_yr and cr_tbt_yr columns if they exist
    print("\n🔄 Checking and dropping existing Yearly CR columns...")
    cursor.execute("""
        ALTER TABLE data_unique_exim 
        DROP COLUMN IF EXISTS cr_sps_yr,
        DROP COLUMN IF EXISTS cr_tbt_yr;
    """)
    conn.commit()
    print("✓ Old Yearly CR columns dropped (if existed)")
    
    # Step 0.1: Add new cr_sps_yr and cr_tbt_yr columns
    print("\n🔄 Creating new Yearly CR columns...")
    cursor.execute("""
        ALTER TABLE data_unique_exim 
        ADD COLUMN cr_sps_yr NUMERIC(10, 4),
        ADD COLUMN cr_tbt_yr NUMERIC(10, 4);
    """)
    conn.commit()
    print("✓ New Yearly CR columns created")
    
    # List of years
    years_list = [2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024]
    print(f"\n✓ Processing years: {years_list}")
    print(f"✓ Total years: {len(years_list)}")
    
    total_all_years = 0
    
    for year_num, year in enumerate(years_list, 1):
        print("\n" + "=" * 70)
        print(f"[Year {year_num}/{len(years_list)}] Processing year: {year}")
        print("=" * 70)
        
        # Step 1: Hitung rerata CR tahunan dan simpan dalam temp table
        print(f"\n🔄 Menghitung Rerata CR Tahunan untuk tahun {year}...")
        cursor.execute("""
            DROP TABLE IF EXISTS temp_cr_yearly;
            
            CREATE TEMP TABLE temp_cr_yearly AS
            SELECT
                hs06,
                country,
                year,
                AVG(cr_sps) AS avg_cr_sps,
                AVG(cr_tbt) AS avg_cr_tbt
            FROM data_unique_exim
            WHERE year = %s
            GROUP BY hs06, country, year;
            
            CREATE INDEX idx_temp_cr_yearly ON temp_cr_yearly(hs06, country, year);
        """, (year,))
        conn.commit()
        print(f"✓ Temp table created for year {year}")
        
        # Step 2: Hitung total rows yang perlu diupdate
        cursor.execute("""
            SELECT COUNT(*) 
            FROM data_unique_exim t
            WHERE year = %s
              AND EXISTS (
                SELECT 1 FROM temp_cr_yearly cr
                WHERE t.hs06 = cr.hs06
                  AND t.country = cr.country
                  AND t.year = cr.year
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
            
            # Kita update berdasarkan ctid untuk performa, join dengan temp table
            # Note: Kita perlu join balik ke data_unique_exim untuk mendapatkan ctid yang sesuai
            # dengan kriteria hs06, country, year yang ada di temp table.
            
            cursor.execute("""
                WITH batch_rows AS (
                    SELECT t.ctid, cr.avg_cr_sps, cr.avg_cr_tbt
                    FROM data_unique_exim t
                    INNER JOIN temp_cr_yearly cr
                        ON t.hs06 = cr.hs06
                       AND t.country = cr.country
                       AND t.year = cr.year
                    WHERE t.year = %s
                    ORDER BY t.ctid
                    LIMIT %s OFFSET %s
                )
                UPDATE data_unique_exim t
                SET cr_sps_yr = b.avg_cr_sps,
                    cr_tbt_yr = b.avg_cr_tbt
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
        cursor.execute("DROP TABLE IF EXISTS temp_cr_yearly;")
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
