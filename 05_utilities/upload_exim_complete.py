import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import sys
import os

# Database configuration
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

# File configuration
INPUT_FILE = r"D:\LULUS UI\codes\data export\exim_complete.csv"
TABLE = "data_exim_complete"
BATCH_SIZE = 10_000

print("=" * 70)
print("UPLOAD CSV TO DATABASE - data_exim_complete")
print("=" * 70)

# ========== READ CSV ==========
print(f"\n🔄 Membaca file CSV...")
try:
    df = pd.read_csv(INPUT_FILE)
    
    # Drop kolom 'Unnamed: 0' jika ada (dari index)
    if 'Unnamed: 0' in df.columns:
        df = df.drop('Unnamed: 0', axis=1)
        print(f"✓ Kolom 'Unnamed: 0' dihapus")
    
    print(f"✓ Total baris: {len(df)}")
    print(f"✓ Total kolom: {len(df.columns)}")
    print(f"✓ Kolom: {list(df.columns)}")
except Exception as e:
    print(f"✗ Gagal membaca CSV: {e}")
    sys.exit(1)

# ========== CONNECT TO DATABASE ==========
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
    print(f"\n🔄 Menghapus tabel lama '{TABLE}' (jika ada)...")
    cursor.execute(f"DROP TABLE IF EXISTS {TABLE} CASCADE;")
    conn.commit()
    print(f"✓ Tabel lama dihapus")
    
    # ========== CREATE TABLE WITH PROPER TYPES ==========
    print(f"\n🔄 Membuat tabel '{TABLE}'...")
    
    create_table_sql = f"""
    CREATE TABLE {TABLE} (
        id SERIAL PRIMARY KEY,
        hs06 VARCHAR,
        hs10 VARCHAR,
        deskripsi_hs TEXT,
        year INTEGER,
        country VARCHAR,
        month INTEGER,
        nilai_impor_usd NUMERIC,
        nilai_impor_kg NUMERIC,
        nilai_expor_usd NUMERIC,
        nilai_expor_kg NUMERIC,
        iso3_code INTEGER,
        iso3_txt VARCHAR
    );
    """
    
    cursor.execute(create_table_sql)
    conn.commit()
    print(f"✓ Tabel '{TABLE}' berhasil dibuat")
    
    # ========== INSERT DATA ==========
    print(f"\n🔄 Insert data dengan batching ({BATCH_SIZE} baris/batch)...")
    
    columns = list(df.columns)
    columns_str = ", ".join(columns)
    
    total_inserted = 0
    total_batches = (len(df) + BATCH_SIZE - 1) // BATCH_SIZE
    
    for batch_num, i in enumerate(range(0, len(df), BATCH_SIZE), 1):
        batch = df.iloc[i:i+BATCH_SIZE]
        
        # Convert DataFrame to list of tuples
        data = [tuple(row) for row in batch.values]
        
        # Create placeholders
        placeholders = "(" + ", ".join(["%s"] * len(columns)) + ")"
        insert_query = f"INSERT INTO {TABLE} ({columns_str}) VALUES %s"
        
        try:
            execute_values(cursor, insert_query, data, template=placeholders, page_size=1000)
            conn.commit()
            total_inserted += len(batch)
            progress = (total_inserted / len(df)) * 100
            print(f"  [{batch_num}/{total_batches}] ✓ {total_inserted:,}/{len(df):,} baris ({progress:.1f}%)")
        except Exception as e:
            conn.rollback()
            print(f"  ✗ Error pada batch {batch_num}: {e}")
            raise
    
    # ========== VERIFY DATA ==========
    print(f"\n🔄 Verifikasi data di database...")
    cursor.execute(f"SELECT COUNT(*) FROM {TABLE};")
    db_row_count = cursor.fetchone()[0]
    
    cursor.execute(f"""
    SELECT 
        COUNT(*) as total,
        COUNT(DISTINCT hs06) as unique_hs06,
        COUNT(DISTINCT country) as unique_country,
        COUNT(DISTINCT year) as unique_year
    FROM {TABLE};
    """)
    
    stats = cursor.fetchone()
    print(f"✓ Total baris di DB: {stats[0]:,}")
    print(f"✓ Unique HS06: {stats[1]:,}")
    print(f"✓ Unique Country: {stats[2]:,}")
    print(f"✓ Unique Year: {stats[3]:,}")
    
    # ========== SAMPLE DATA ==========
    print(f"\n🔄 Sample data (5 baris):")
    cursor.execute(f"SELECT * FROM {TABLE} LIMIT 5;")
    samples = cursor.fetchall()
    
    print("-" * 120)
    for row in samples:
        print(row)
    
    # ========== SUMMARY ==========
    print(f"\n{'=' * 70}")
    print(f"✅ SELESAI! Data berhasil diupload")
    print(f"{'=' * 70}")
    print(f"📊 Summary:")
    print(f"   File:           {INPUT_FILE}")
    print(f"   Tabel:          {TABLE}")
    print(f"   Total baris:    {total_inserted:,}")
    print(f"   Total kolom:    {len(columns)}")
    print(f"   Batch size:     {BATCH_SIZE}")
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
