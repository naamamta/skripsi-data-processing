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

# Tables
TABLE_LEFT = "data_exim_complete"
TABLE_RIGHT = "ntm_simplified"
TABLE_NEW = "data_lengkap_imp_val"
OUTPUT_FILE = r"D:\LULUS UI\codes\data export\left_join_result.csv"

# Join keys
JOIN_KEYS = ['hs06', 'year', 'month']

print("=" * 60)
print("LEFT JOIN - data_exim_complete ⬅️ ntm_simplified")
print("=" * 60)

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
    # ========== FETCH DATA WITH LEFT JOIN ==========
    print(f"\n🔄 Melakukan LEFT JOIN...")
    print(f"   Left table:  {TABLE_LEFT}")
    print(f"   Right table: {TABLE_RIGHT}")
    print(f"   Join keys:   {', '.join(JOIN_KEYS)}")
    
    # Build join condition
    join_condition = " AND ".join([f"a.{key} = b.{key}" for key in JOIN_KEYS])
    
    query = f"""
    SELECT *
    FROM {TABLE_LEFT} a
    LEFT JOIN {TABLE_RIGHT} b
    ON {join_condition}
    """
    
    print(f"\n🔄 Menjalankan query...")
    df = pd.read_sql(query, conn)
    
    print(f"✓ Data berhasil diambil: {len(df)} baris")
    print(f"✓ Total kolom: {len(df.columns)}")
    
    # ========== SAVE TO CSV ==========
    print(f"\n🔄 Menyimpan hasil ke CSV...")
    df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8')
    print(f"✓ Disimpan ke: {OUTPUT_FILE}")
    
    # ========== CREATE NEW TABLE ==========
    print(f"\n🔄 Membuat tabel baru '{TABLE_NEW}'...")
    
    # Drop table if exists
    try:
        cursor.execute(f"DROP TABLE IF EXISTS {TABLE_NEW} CASCADE;")
        conn.commit()
        print(f"  ✓ Tabel lama '{TABLE_NEW}' dihapus (jika ada)")
    except:
        pass
    
    # Map pandas dtype to PostgreSQL type
    def get_postgres_type(dtype):
        if 'int' in str(dtype):
            return 'INTEGER'
        elif 'float' in str(dtype):
            return 'NUMERIC'
        elif 'object' in str(dtype):
            return 'TEXT'
        elif 'bool' in str(dtype):
            return 'BOOLEAN'
        else:
            return 'TEXT'
    
    # Generate CREATE TABLE statement
    create_table_sql = f"CREATE TABLE {TABLE_NEW} (\n"
    create_table_sql += "    id SERIAL PRIMARY KEY,\n"
    
    column_defs = []
    for col in df.columns:
        pg_type = get_postgres_type(df[col].dtype)
        column_defs.append(f"    {col} {pg_type}")
    
    create_table_sql += ",\n".join(column_defs)
    create_table_sql += "\n);"
    
    cursor.execute(create_table_sql)
    conn.commit()
    print(f"✓ Tabel '{TABLE_NEW}' berhasil dibuat")
    
    # ========== INSERT DATA ==========
    print(f"\n🔄 Insert data ke tabel '{TABLE_NEW}'...")
    
    columns = list(df.columns)
    columns_str = ", ".join(columns)
    
    BATCH_SIZE = 5_000
    total_inserted = 0
    total_batches = (len(df) + BATCH_SIZE - 1) // BATCH_SIZE
    
    for batch_num, i in enumerate(range(0, len(df), BATCH_SIZE), 1):
        batch = df.iloc[i:i+BATCH_SIZE]
        data = [tuple(row) for row in batch.values]
        
        placeholders = "(" + ", ".join(["%s"] * len(columns)) + ")"
        insert_query = f"INSERT INTO {TABLE_NEW} ({columns_str}) VALUES %s"
        
        try:
            execute_values(cursor, insert_query, data, template=placeholders, page_size=500)
            conn.commit()
            total_inserted += len(batch)
            progress = (total_inserted / len(df)) * 100
            print(f"  [{batch_num}/{total_batches}] ✓ {total_inserted}/{len(df)} baris ({progress:.1f}%)")
        except Exception as e:
            conn.rollback()
            print(f"  ✗ Error pada batch {batch_num}: {e}")
            raise
    
    # ========== SUMMARY ==========
    print(f"\n{'=' * 60}")
    print(f"✅ SELESAI!")
    print(f"{'=' * 60}")
    print(f"📊 Join Summary:")
    print(f"   Left table:   {TABLE_LEFT}")
    print(f"   Right table:  {TABLE_RIGHT}")
    print(f"   Join type:    LEFT JOIN")
    print(f"   Join keys:    {', '.join(JOIN_KEYS)}")
    print(f"   Total baris:  {len(df)}")
    print(f"   Total kolom:  {len(df.columns)}")
    print(f"\n📁 Output:")
    print(f"   CSV file:     {OUTPUT_FILE}")
    print(f"   New table:    {TABLE_NEW}")
    print(f"   DB rows:      {total_inserted}")
    print(f"{'=' * 60}")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    conn.rollback()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()
