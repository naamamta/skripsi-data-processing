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

try:
    print("=" * 70)
    print("CREATE DISTINCT TABLE - ALL YEARS (2014-2024)")
    print("=" * 70)
    
    # Years list
    years_list = [2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024]
    print(f"\n✓ Processing years: {years_list}")
    print(f"✓ Total tahun: {len(years_list)}")
    
    # Step 1: Check if table already exists
    print("\n🔄 Mengecek table yang sudah ada...")
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM information_schema.tables 
            WHERE table_name = 'data_unique_exim'
        );
    """)
    table_exists = cursor.fetchone()[0]
    
    if table_exists:
        print("✓ Table 'data_unique_exim' sudah ada. Menghapus...")
        cursor.execute("DROP TABLE IF EXISTS data_unique_exim CASCADE;")
        conn.commit()
        print("✓ Table berhasil dihapus")
    
    # Step 2: Count total rows before
    print("\n🔄 Menghitung total rows di data_lengkap_imp_val...")
    cursor.execute("""
        SELECT COUNT(*) as total_rows
        FROM data_lengkap_imp_val
        WHERE year IN (%s);
    """ % ','.join(map(str, years_list)))
    total_rows_before = cursor.fetchone()[0]
    print(f"✓ Total rows: {total_rows_before:,}")
    
    # Step 3: Count distinct rows
    print("\n🔄 Menghitung distinct rows...")
    cursor.execute("""
        SELECT COUNT(DISTINCT (country, hs06, year, month)) as distinct_count
        FROM data_lengkap_imp_val
        WHERE year IN (%s);
    """ % ','.join(map(str, years_list)))
    distinct_count = cursor.fetchone()[0]
    print(f"✓ Distinct rows: {distinct_count:,}")
    print(f"✓ Duplikat yang akan dihapus: {total_rows_before - distinct_count:,}")
    
    # Step 4: Create new table with distinct rows
    print("\n" + "=" * 70)
    print("🔄 Creating new table with DISTINCT ON...")
    print("=" * 70)
    
    cursor.execute("""
        CREATE TABLE data_unique_exim AS
        SELECT DISTINCT ON (country, hs06, year, month) *
        FROM data_lengkap_imp_val
        WHERE year IN (%s)
        ORDER BY country, hs06, year, month, ctid;
    """ % ','.join(map(str, years_list)))
    
    conn.commit()
    print("✓ Table 'data_unique_exim' berhasil dibuat")
    
    # Step 5: Count rows in new table
    print("\n🔄 Verifikasi hasil...")
    cursor.execute("SELECT COUNT(*) FROM data_unique_exim;")
    new_table_count = cursor.fetchone()[0]
    print(f"✓ Total rows di data_unique_exim: {new_table_count:,}")
    
    # Step 6: Get column info
    print("\n🔄 Struktur table:")
    cursor.execute("""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = 'data_unique_exim'
        ORDER BY ordinal_position;
    """)
    columns = cursor.fetchall()
    print(f"✓ Total columns: {len(columns)}")
    for col_name, col_type in columns[:5]:
        print(f"   - {col_name}: {col_type}")
    print(f"   ... ({len(columns) - 5} more columns)")
    
    # Step 7: Summary
    print("\n" + "=" * 70)
    print("✅ SELESAI!")
    print("=" * 70)
    print(f"📊 Summary:")
    print(f"   Original table rows: {total_rows_before:,}")
    print(f"   Distinct rows:      {new_table_count:,}")
    print(f"   Duplikat removed:   {total_rows_before - new_table_count:,}")
    print(f"   Years processed:    {len(years_list)}")
    print(f"   New table:          data_unique_exim")
    print("=" * 70)

except Exception as e:
    conn.rollback()
    print(f"\n❌ Error: {e}")
    raise

finally:
    cursor.close()
    conn.close()
