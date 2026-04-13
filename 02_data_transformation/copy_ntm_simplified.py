import psycopg2
import sys

# Database configuration
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

# Tables
SOURCE_TABLE = "ntm"
TARGET_TABLE = "ntm_simplified"

# Kolom yang akan diambil
SELECTED_COLUMNS = [
    'hs06', 'hs22', 'hs22_desc', 'tahun', 'bulan', 
    'trf', 'd_ntm', 'd_sps', 'd_tbt'
]

print("=" * 70)
print("COPY TABLE WITH SELECTED COLUMNS - ntm → ntm_simplified")
print("=" * 70)

# Koneksi ke database
print(f"\n🔄 Menghubungkan ke database...")
try:
    conn = psycopg2.connect(
        host=HOST, 
        user=USER, 
        password=PASSWORD, 
        dbname=DBNAME, 
        port=PORT
    )
    cursor = conn.cursor()
    print("✓ Koneksi berhasil")
except Exception as e:
    print(f"✗ Gagal koneksi: {e}")
    sys.exit(1)

try:
    # ========== DROP TABLE IF EXISTS ==========
    print(f"\n🔄 Menghapus tabel lama '{TARGET_TABLE}' (jika ada)...")
    cursor.execute(f"DROP TABLE IF EXISTS {TARGET_TABLE} CASCADE;")
    conn.commit()
    print(f"✓ Tabel lama dihapus")
    
    # ========== GET COLUMN TYPES ==========
    print(f"\n🔄 Mengambil informasi tipe data kolom dari '{SOURCE_TABLE}'...")
    cursor.execute(f"""
    SELECT column_name, data_type
    FROM information_schema.columns
    WHERE table_name = '{SOURCE_TABLE}'
    ORDER BY ordinal_position
    """)
    
    all_columns = cursor.fetchall()
    column_types = {col_name: col_type for col_name, col_type in all_columns}
    
    print(f"✓ Total kolom di source: {len(all_columns)}")
    
    # ========== CREATE TABLE ==========
    print(f"\n🔄 Membuat tabel '{TARGET_TABLE}' dengan kolom pilihan...")
    
    create_table_sql = f"CREATE TABLE {TARGET_TABLE} (\n"
    create_table_sql += "    id SERIAL PRIMARY KEY,\n"
    
    col_defs = []
    for col_name in SELECTED_COLUMNS:
        if col_name in column_types:
            col_type = column_types[col_name]
            col_defs.append(f"    {col_name} {col_type}")
        else:
            print(f"  ⚠ Kolom '{col_name}' tidak ditemukan di source table")
    
    create_table_sql += ",\n".join(col_defs)
    create_table_sql += "\n);"
    
    cursor.execute(create_table_sql)
    conn.commit()
    print(f"✓ Tabel '{TARGET_TABLE}' berhasil dibuat")
    
    # ========== INSERT DATA ==========
    print(f"\n🔄 Menyalin data dari '{SOURCE_TABLE}' ke '{TARGET_TABLE}'...")
    
    columns_str = ", ".join(SELECTED_COLUMNS)
    insert_sql = f"""
    INSERT INTO {TARGET_TABLE} ({columns_str})
    SELECT {columns_str}
    FROM {SOURCE_TABLE}
    """
    
    cursor.execute(insert_sql)
    conn.commit()
    rows_copied = cursor.rowcount
    
    print(f"✓ {rows_copied:,} baris berhasil disalin")
    
    # ========== VERIFY DATA ==========
    print(f"\n🔄 Verifikasi data...")
    
    cursor.execute(f"SELECT COUNT(*) FROM {TARGET_TABLE};")
    target_count = cursor.fetchone()[0]
    
    cursor.execute(f"SELECT COUNT(*) FROM {SOURCE_TABLE};")
    source_count = cursor.fetchone()[0]
    
    print(f"✓ Baris di source ({SOURCE_TABLE}):  {source_count:,}")
    print(f"✓ Baris di target ({TARGET_TABLE}): {target_count:,}")
    
    # ========== SHOW SAMPLE DATA ==========
    print(f"\n🔄 Sample data dari '{TARGET_TABLE}' (5 baris):")
    cursor.execute(f"SELECT * FROM {TARGET_TABLE} LIMIT 5;")
    
    # Get column names for display
    col_names = [desc[0] for desc in cursor.description]
    samples = cursor.fetchall()
    
    print("-" * 120)
    print(f"{'ID':<6} | " + " | ".join([f"{col:<20}" for col in col_names[1:]]))
    print("-" * 120)
    
    for row in samples:
        row_str = f"{row[0]:<6} | "
        row_str += " | ".join([str(val)[:20].ljust(20) for val in row[1:]])
        print(row_str)
    
    # ========== SUMMARY ==========
    print(f"\n{'=' * 70}")
    print(f"✅ SELESAI! Tabel berhasil dicopy")
    print(f"{'=' * 70}")
    print(f"📊 Summary:")
    print(f"   Source table:       {SOURCE_TABLE}")
    print(f"   Target table:       {TARGET_TABLE}")
    print(f"   Total kolom:        {len(SELECTED_COLUMNS)}")
    print(f"   Kolom dipilih:      {', '.join(SELECTED_COLUMNS)}")
    print(f"   Total baris:        {target_count:,}")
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
