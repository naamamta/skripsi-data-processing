import psycopg2
import sys

HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

TABLE = "data_lengkap_imp_val"
TEST_BATCH_SIZE = 10  # Test dengan 10 kombinasi dulu

print("=" * 70)
print(f"TEST 1 BATCH - cr_sps & cr_tbt Calculation")
print("=" * 70)

try:
    conn = psycopg2.connect(
        host=HOST, user=USER, password=PASSWORD, 
        dbname=DBNAME, port=PORT
    )
    cursor = conn.cursor()
    print("✓ Koneksi berhasil")
    
    # ========== PILIH 10 KOMBINASI UNTUK TEST ==========
    print(f"\n🔄 Memilih {TEST_BATCH_SIZE} kombinasi untuk test...")
    cursor.execute(f"""
    SELECT DISTINCT country, hs06, year, month
    FROM {TABLE}
    WHERE country IS NOT NULL 
      AND hs06 IS NOT NULL
      AND year IS NOT NULL
      AND month IS NOT NULL
    LIMIT {TEST_BATCH_SIZE};
    """)
    
    test_combinations = cursor.fetchall()
    print(f"✓ {len(test_combinations)} kombinasi dipilih:")
    for i, combo in enumerate(test_combinations, 1):
        print(f"   {i}. Country: {combo[0]}, HS06: {combo[1]}, Year: {combo[2]}, Month: {combo[3]}")
    
    # ========== CEK DATA SEBELUM UPDATE ==========
    print(f"\n🔄 Cek data SEBELUM kalkulasi untuk kombinasi pertama...")
    first_combo = test_combinations[0]
    cursor.execute(f"""
    SELECT 
        country, hs06, year, month,
        nilai_impor_usd, d_sps, d_tbt,
        cr_sps, cr_tbt
    FROM {TABLE}
    WHERE country = %s AND hs06 = %s AND year = %s AND month = %s
    LIMIT 5;
    """, first_combo)
    
    before_data = cursor.fetchall()
    print(f"\n📋 Sample data SEBELUM (5 baris):")
    print("-" * 120)
    for row in before_data:
        print(f"Country: {row[0]}, HS06: {row[1]}, Year: {row[2]}, Month: {row[3]}")
        print(f"  nilai_impor_usd: {row[4]}, d_sps: {row[5]}, d_tbt: {row[6]}")
        print(f"  cr_sps: {row[7]}, cr_tbt: {row[8]}")
        print("-" * 120)
    
    # ========== HITUNG MANUAL UNTUK VERIFIKASI ==========
    print(f"\n🔄 Hitung manual untuk kombinasi pertama...")
    cursor.execute(f"""
    SELECT
        SUM(nilai_impor_usd) AS total_val,
        SUM(nilai_impor_usd * COALESCE(d_sps, 0)) AS sps_val,
        SUM(nilai_impor_usd * COALESCE(d_tbt, 0)) AS tbt_val,
        COUNT(*) as total_rows
    FROM {TABLE}
    WHERE country = %s AND hs06 = %s AND year = %s AND month = %s;
    """, first_combo)
    
    calc = cursor.fetchone()
    total_val = calc[0] if calc[0] else 0
    sps_val = calc[1] if calc[1] else 0
    tbt_val = calc[2] if calc[2] else 0
    row_count = calc[3]
    
    expected_cr_sps = sps_val / total_val if total_val != 0 else None
    expected_cr_tbt = tbt_val / total_val if total_val != 0 else None
    
    print(f"   Total rows: {row_count}")
    print(f"   SUM(nilai_impor_usd): {total_val}")
    print(f"   SUM(nilai_impor_usd * d_sps): {sps_val}")
    print(f"   SUM(nilai_impor_usd * d_tbt): {tbt_val}")
    print(f"   Expected cr_sps: {expected_cr_sps}")
    print(f"   Expected cr_tbt: {expected_cr_tbt}")
    
    # ========== LAKUKAN UPDATE UNTUK TEST BATCH ==========
    print(f"\n🔄 Melakukan UPDATE untuk {len(test_combinations)} kombinasi...")
    
    # Buat regular table untuk test combinations (temp table tidak support)
    cursor.execute("DROP TABLE IF EXISTS test_combinations_temp CASCADE;")
    cursor.execute("""
    CREATE TABLE test_combinations_temp (
        country VARCHAR,
        hs06 VARCHAR,
        year INTEGER,
        month INTEGER
    );
    """)
    
    # Insert test combinations
    for combo in test_combinations:
        cursor.execute("""
        INSERT INTO test_combinations_temp (country, hs06, year, month)
        VALUES (%s, %s, %s, %s);
        """, combo)
    
    conn.commit()
    print(f"✓ Test combinations disimpan ke table")
    
    # Perform UPDATE
    update_sql = f"""
    WITH agg AS (
        SELECT
            t.country,
            t.hs06,
            t.year,
            t.month,
            SUM(t.nilai_impor_usd) AS total_val,
            SUM(t.nilai_impor_usd * COALESCE(t.d_sps, 0)) AS sps_val,
            SUM(t.nilai_impor_usd * COALESCE(t.d_tbt, 0)) AS tbt_val
        FROM {TABLE} t
        INNER JOIN test_combinations_temp tc 
            ON t.country = tc.country 
            AND t.hs06 = tc.hs06
            AND t.year = tc.year
            AND t.month = tc.month
        GROUP BY t.country, t.hs06, t.year, t.month
    )
    UPDATE {TABLE} t
    SET
        cr_sps = agg.sps_val / NULLIF(agg.total_val, 0),
        cr_tbt = agg.tbt_val / NULLIF(agg.total_val, 0)
    FROM agg
    WHERE t.country = agg.country
      AND t.hs06 = agg.hs06
      AND t.year = agg.year
      AND t.month = agg.month;
    """
    
    cursor.execute(update_sql)
    rows_updated = cursor.rowcount
    conn.commit()
    print(f"✓ {rows_updated} rows updated")
    
    # ========== CEK DATA SETELAH UPDATE ==========
    print(f"\n🔄 Cek data SETELAH kalkulasi untuk kombinasi pertama...")
    cursor.execute(f"""
    SELECT 
        country, hs06, year, month,
        nilai_impor_usd, d_sps, d_tbt,
        cr_sps, cr_tbt
    FROM {TABLE}
    WHERE country = %s AND hs06 = %s AND year = %s AND month = %s
    LIMIT 5;
    """, first_combo)
    
    after_data = cursor.fetchall()
    print(f"\n📋 Sample data SETELAH (5 baris):")
    print("-" * 120)
    for row in after_data:
        print(f"Country: {row[0]}, HS06: {row[1]}, Year: {row[2]}, Month: {row[3]}")
        print(f"  nilai_impor_usd: {row[4]}, d_sps: {row[5]}, d_tbt: {row[6]}")
        print(f"  cr_sps: {row[7]}, cr_tbt: {row[8]}")
        print("-" * 120)
    
    # ========== VERIFIKASI HASIL ==========
    print(f"\n🔄 Verifikasi hasil...")
    actual_cr_sps = after_data[0][7]
    actual_cr_tbt = after_data[0][8]
    
    print(f"\n📊 VERIFIKASI untuk kombinasi pertama:")
    print(f"   Expected cr_sps: {expected_cr_sps}")
    print(f"   Actual cr_sps:   {actual_cr_sps}")
    if expected_cr_sps and actual_cr_sps:
        diff_sps = abs(expected_cr_sps - actual_cr_sps)
        print(f"   Difference:      {diff_sps:.10f}")
        if diff_sps < 0.0001:
            print(f"   ✅ MATCH!")
        else:
            print(f"   ⚠️  NOT MATCH!")
    
    print(f"\n   Expected cr_tbt: {expected_cr_tbt}")
    print(f"   Actual cr_tbt:   {actual_cr_tbt}")
    if expected_cr_tbt and actual_cr_tbt:
        diff_tbt = abs(expected_cr_tbt - actual_cr_tbt)
        print(f"   Difference:      {diff_tbt:.10f}")
        if diff_tbt < 0.0001:
            print(f"   ✅ MATCH!")
        else:
            print(f"   ⚠️  NOT MATCH!")
    
    # ========== SUMMARY SEMUA TEST COMBINATIONS ==========
    print(f"\n🔄 Summary untuk semua {len(test_combinations)} kombinasi...")
    cursor.execute(f"""
    SELECT 
        COUNT(*) as total_updated,
        COUNT(cr_sps) as cr_sps_not_null,
        COUNT(cr_tbt) as cr_tbt_not_null,
        AVG(cr_sps) as avg_cr_sps,
        AVG(cr_tbt) as avg_cr_tbt
    FROM {TABLE} t
    INNER JOIN test_combinations_temp tc 
        ON t.country = tc.country 
        AND t.hs06 = tc.hs06
        AND t.year = tc.year
        AND t.month = tc.month;
    """)
    
    stats = cursor.fetchone()
    print(f"   Total rows updated:     {stats[0]}")
    print(f"   cr_sps NOT NULL:        {stats[1]} ({stats[1]/stats[0]*100:.1f}%)")
    print(f"   cr_tbt NOT NULL:        {stats[2]} ({stats[2]/stats[0]*100:.1f}%)")
    print(f"   Avg cr_sps:             {stats[3]:.6f}" if stats[3] else "   Avg cr_sps: NULL")
    print(f"   Avg cr_tbt:             {stats[4]:.6f}" if stats[4] else "   Avg cr_tbt: NULL")
    
    # Drop table
    cursor.execute("DROP TABLE IF EXISTS test_combinations_temp CASCADE;")
    conn.commit()
    
    print(f"\n{'=' * 70}")
    print(f"✅ TEST SELESAI!")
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
