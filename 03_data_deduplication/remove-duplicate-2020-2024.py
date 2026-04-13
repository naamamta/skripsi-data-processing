import psycopg2

# Koneksi database
conn = psycopg2.connect(
    host="ap-southeast-2.sql.xata.sh",
    database="data-naam",
    user="fplm7j",
    password="xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2",
    options='-c statement_timeout=1800000'  # 30 minutes timeout
)
conn.autocommit = False
cursor = conn.cursor()

BATCH_SIZE = 10000  # Hapus 100k rows per batch

try:
    print("=" * 70)
    print("REMOVE DUPLICATES - YEARS 2020-2024 (Engine 2)")
    print("=" * 70)
    
    # Hardcoded years for this engine: 2020-2024
    unique_years = [2020, 2021, 2022, 2023, 2024]
    print(f"\n✓ Processing years: {unique_years}")
    print(f"✓ Total tahun: {len(unique_years)}")
    
    # Step 1: Check total duplicates for these years
    print("\n🔄 Mengecek duplikat untuk tahun 2020-2024...")
    cursor.execute("""
        SELECT COUNT(*) - COUNT(DISTINCT (country, hs06, year, month)) AS duplicate_count
        FROM data_lengkap_imp_val
        WHERE year IN (2020, 2021, 2022, 2023, 2024);
    """)
    total_duplicates = cursor.fetchone()[0]
    print(f"✓ Total duplikat ditemukan: {total_duplicates:,}")
    
    if total_duplicates == 0:
        print("✅ Tidak ada duplikat. Proses selesai.")
        conn.close()
        exit()
    
    # Step 2: Delete duplicates by year
    print("\n" + "=" * 70)
    print("🔄 Menghapus duplikat per tahun...")
    print("=" * 70)
    
    total_deleted = 0
    
    for year_num, year in enumerate(unique_years, 1):
        print(f"\n[Year {year_num}/{len(unique_years)}] Processing year: {year}")
        
        # Check duplicates for this year
        cursor.execute("""
            SELECT COUNT(*) - COUNT(DISTINCT (country, hs06, month)) AS duplicate_count
            FROM data_lengkap_imp_val
            WHERE year = %s;
        """, (year,))
        year_duplicates = cursor.fetchone()[0]
        
        if year_duplicates == 0:
            print(f"  ✓ No duplicates for year {year}")
            continue
        
        print(f"  Duplikat ditemukan: {year_duplicates:,}")
        
        # Delete duplicates for this year in batches
        year_deleted = 0
        batch_num = 0
        
        while True:
            batch_num += 1
            print(f"    Batch {batch_num}: Deleting up to {BATCH_SIZE:,} rows...")
            
            cursor.execute("""
                DELETE FROM data_lengkap_imp_val
                WHERE ctid IN (
                    SELECT t.ctid
                    FROM data_lengkap_imp_val t
                    WHERE year = %s
                      AND ctid NOT IN (
                          SELECT MIN(ctid)
                          FROM data_lengkap_imp_val
                          WHERE year = %s
                          GROUP BY country, hs06, month
                      )
                    LIMIT %s
                );
            """, (year, year, BATCH_SIZE))
            
            rows_deleted = cursor.rowcount
            conn.commit()
            
            year_deleted += rows_deleted
            total_deleted += rows_deleted
            
            if rows_deleted == 0:
                break
            
            print(f"    ✓ Batch {batch_num}: {rows_deleted:,} rows deleted")
            print(f"    📊 Year progress: {year_deleted:,} / {year_duplicates:,}")
            print(f"    📊 Total progress: {total_deleted:,} / {total_duplicates:,}")
            
            if rows_deleted < BATCH_SIZE:
                break
        
        print(f"  ✅ Year {year} complete: {year_deleted:,} duplikat dihapus")
    
    # Step 3: Final verification
    print("\n" + "=" * 70)
    print("🔄 Verifikasi hasil akhir...")
    cursor.execute("""
        SELECT COUNT(*) - COUNT(DISTINCT (country, hs06, year, month)) AS remaining_duplicates
        FROM data_lengkap_imp_val
        WHERE year IN (2020, 2021, 2022, 2023, 2024);
    """)
    remaining = cursor.fetchone()[0]
    
    print(f"\n✅ SELESAI!")
    print(f"📊 Summary:")
    print(f"   Total years:       {len(unique_years)}")
    print(f"   Total deleted:     {total_deleted:,}")
    print(f"   Remaining dupl:    {remaining}")
    print("=" * 70)

except Exception as e:
    conn.rollback()
    print(f"❌ Error: {e}")
    raise

finally:
    cursor.close()
    conn.close()
