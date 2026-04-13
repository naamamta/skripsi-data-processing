import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import duckdb
import sys

# Database configuration (PostgreSQL)
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

# Tables
PARENT_TABLE = "data_import_val_bps"
JOIN_TABLES = [
    "data_export_val_bps",
    "data_import_qty_bps",
    "data_export_qty_bps"
]
OUTPUT_TABLE = "data_exim_all"
OUTPUT_FILE = r"D:\LULUS UI\codes\data export\all_exim_left_join.csv"

# Join keys
JOIN_KEYS = ['hs06', 'country', 'tahun', 'bulan']

print("=" * 70)
print("LEFT JOIN - ALL EXIM TABLES (using DuckDB)")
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
    # ========== LOAD DATA FROM POSTGRESQL TO DUCKDB ==========
    print(f"\n🔄 Mengambil data dari PostgreSQL...")
    
    # Load setiap tabel ke pandas
    tables_data = {}
    
    print(f"   Loading {PARENT_TABLE}...")
    tables_data[PARENT_TABLE] = pd.read_sql(f"SELECT * FROM {PARENT_TABLE}", conn)
    print(f"   ✓ {len(tables_data[PARENT_TABLE])} baris")
    
    for table in JOIN_TABLES:
        print(f"   Loading {table}...")
        tables_data[table] = pd.read_sql(f"SELECT * FROM {table}", conn)
        print(f"   ✓ {len(tables_data[table])} baris")
    
    # Tutup koneksi PostgreSQL
    cursor.close()
    conn.close()
    print(f"\n✓ Semua data berhasil diambil dari PostgreSQL")
    
    # ========== PERFORM JOIN WITH DUCKDB ==========
    print(f"\n🔄 Melakukan LEFT JOIN dengan DuckDB...")
    print(f"   Parent table:  {PARENT_TABLE}")
    print(f"   Join tables:   {', '.join(JOIN_TABLES)}")
    print(f"   Join keys:     {', '.join(JOIN_KEYS)}")
    
    # Create DuckDB connection
    duck_conn = duckdb.connect(':memory:')
    
    # Register DataFrames sebagai tabel di DuckDB
    duck_conn.register('parent', tables_data[PARENT_TABLE])
    duck_conn.register('export_val', tables_data[JOIN_TABLES[0]])
    duck_conn.register('import_qty', tables_data[JOIN_TABLES[1]])
    duck_conn.register('export_qty', tables_data[JOIN_TABLES[2]])
    
    # Build join conditions
    join_condition_1 = " AND ".join([f"a.{key} = b.{key}" for key in JOIN_KEYS])
    join_condition_2 = " AND ".join([f"a.{key} = c.{key}" for key in JOIN_KEYS])
    join_condition_3 = " AND ".join([f"a.{key} = d.{key}" for key in JOIN_KEYS])
    
    # DuckDB query dengan EXCLUDE untuk menghapus duplicate columns
    query = f"""
    SELECT 
        a.*,
        b.* EXCLUDE ({', '.join(JOIN_KEYS)}),
        c.* EXCLUDE ({', '.join(JOIN_KEYS)}),
        d.* EXCLUDE ({', '.join(JOIN_KEYS)})
    FROM parent a
    LEFT JOIN export_val b ON {join_condition_1}
    LEFT JOIN import_qty c ON {join_condition_2}
    LEFT JOIN export_qty d ON {join_condition_3}
    """
    
    print(f"\n🔄 Menjalankan query di DuckDB...")
    df = duck_conn.execute(query).fetchdf()
    duck_conn.close()
    
    print(f"✓ Data berhasil di-join: {len(df)} baris")
    print(f"✓ Total kolom: {len(df.columns)}")
    
    # ========== SAVE TO CSV ==========
    print(f"\n🔄 Menyimpan hasil ke CSV...")
    df.to_csv(OUTPUT_FILE, index=False, encoding='utf-8')
    print(f"✓ Disimpan ke: {OUTPUT_FILE}")
    
    # ========== CREATE NEW TABLE IN POSTGRESQL ==========
    print(f"\n🔄 Membuat tabel baru '{OUTPUT_TABLE}' di PostgreSQL...")
    
    # Reconnect untuk create table
    pg_conn_create = psycopg2.connect(
        host=HOST, 
        user=USER, 
        password=PASSWORD, 
        dbname=DBNAME, 
        port=PORT
    )
    pg_cursor_create = pg_conn_create.cursor()
    
    # Drop table if exists
    try:
        pg_cursor_create.execute(f"DROP TABLE IF EXISTS {OUTPUT_TABLE} CASCADE;")
        pg_conn_create.commit()
        print(f"  ✓ Tabel lama '{OUTPUT_TABLE}' dihapus (jika ada)")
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
    create_table_sql = f"CREATE TABLE {OUTPUT_TABLE} (\n"
    create_table_sql += "    id SERIAL PRIMARY KEY,\n"
    
    column_defs = []
    for col in df.columns:
        pg_type = get_postgres_type(df[col].dtype)
        column_defs.append(f"    {col} {pg_type}")
    
    create_table_sql += ",\n".join(column_defs)
    create_table_sql += "\n);"
    
    pg_cursor_create.execute(create_table_sql)
    pg_conn_create.commit()
    pg_cursor_create.close()
    pg_conn_create.close()
    print(f"✓ Tabel '{OUTPUT_TABLE}' berhasil dibuat")
    
    # ========== INSERT DATA TO POSTGRESQL ==========
    print(f"\n🔄 Koneksi ulang ke PostgreSQL untuk insert data...")
    
    # Reconnect ke PostgreSQL
    pg_conn = psycopg2.connect(
        host=HOST, 
        user=USER, 
        password=PASSWORD, 
        dbname=DBNAME, 
        port=PORT
    )
    pg_cursor = pg_conn.cursor()
    
    print(f"🔄 Insert data ke tabel '{OUTPUT_TABLE}'...")
    
    columns = list(df.columns)
    columns_str = ", ".join(columns)
    
    BATCH_SIZE = 5_000
    total_inserted = 0
    total_batches = (len(df) + BATCH_SIZE - 1) // BATCH_SIZE
    
    for batch_num, i in enumerate(range(0, len(df), BATCH_SIZE), 1):
        batch = df.iloc[i:i+BATCH_SIZE]
        data = [tuple(row) for row in batch.values]
        
        placeholders = "(" + ", ".join(["%s"] * len(columns)) + ")"
        insert_query = f"INSERT INTO {OUTPUT_TABLE} ({columns_str}) VALUES %s"
        
        try:
            execute_values(pg_cursor, insert_query, data, template=placeholders, page_size=500)
            pg_conn.commit()
            total_inserted += len(batch)
            progress = (total_inserted / len(df)) * 100
            print(f"  [{batch_num}/{total_batches}] ✓ {total_inserted}/{len(df)} baris ({progress:.1f}%)")
        except Exception as e:
            pg_conn.rollback()
            print(f"  ✗ Error pada batch {batch_num}: {e}")
            raise
    
    pg_cursor.close()
    pg_conn.close()
    
    # ========== SUMMARY ==========
    print(f"\n{'=' * 70}")
    print(f"✅ SELESAI!")
    print(f"{'=' * 70}")
    print(f"📊 Join Summary:")
    print(f"   Parent table:    {PARENT_TABLE}")
    print(f"   Join tables:     {', '.join(JOIN_TABLES)}")
    print(f"   Join type:       LEFT JOIN")
    print(f"   Join keys:       {', '.join(JOIN_KEYS)}")
    print(f"   Total baris:     {len(df)}")
    print(f"   Total kolom:     {len(df.columns)}")
    print(f"\n📁 Output:")
    print(f"   CSV file:        {OUTPUT_FILE}")
    print(f"   New table:       {OUTPUT_TABLE}")
    print(f"   DB rows:         {total_inserted}")
    print(f"{'=' * 70}")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
