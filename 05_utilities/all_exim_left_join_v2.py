import duckdb
import psycopg2
import sys
import os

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
print("LEFT JOIN - ALL EXIM TABLES (DuckDB + PostgreSQL)")
print("=" * 70)

def log_step(message):
    print(f"\n➡️  {message}")

duck_conn = None
pg_conn = None

try:
    # ========== SETUP DUCKDB WITH POSTGRES SCANNER ==========
    log_step("Menginisialisasi DuckDB dan postgres_scanner extension")
    duck_conn = duckdb.connect(database=":memory:")
    
    print("   Installing postgres_scanner...")
    try:
        duck_conn.execute("INSTALL postgres_scanner;")
        print("   ✓ postgres_scanner installed")
    except Exception as e:
        print(f"   ⚠ Install warning: {e}")
    
    duck_conn.execute("LOAD postgres_scanner;")
    print("   ✓ postgres_scanner loaded")
    
    # ========== ATTACH POSTGRESQL DATABASE ==========
    log_step("Menghubungkan DuckDB ke PostgreSQL")
    attach_sql = f"""
    ATTACH 'dbname={DBNAME} host={HOST} user={USER} password={PASSWORD} port={PORT}' 
    AS pg_db (TYPE POSTGRES);
    """
    duck_conn.execute(attach_sql)
    print("   ✓ PostgreSQL database attached ke DuckDB")
    
    # ========== BUILD JOIN QUERY ==========
    log_step("Menyiapkan query LEFT JOIN")
    
    # Build join conditions
    join_condition_1 = " AND ".join([f"a.{key} = b.{key}" for key in JOIN_KEYS])
    join_condition_2 = " AND ".join([f"a.{key} = c.{key}" for key in JOIN_KEYS])
    join_condition_3 = " AND ".join([f"a.{key} = d.{key}" for key in JOIN_KEYS])
    
    # DuckDB query with EXCLUDE to avoid duplicate columns
    join_query = f"""
    SELECT 
        a.*,
        b.* EXCLUDE ({', '.join(JOIN_KEYS)}),
        c.* EXCLUDE ({', '.join(JOIN_KEYS)}),
        d.* EXCLUDE ({', '.join(JOIN_KEYS)})
    FROM pg_db.{PARENT_TABLE} a
    LEFT JOIN pg_db.{JOIN_TABLES[0]} b ON {join_condition_1}
    LEFT JOIN pg_db.{JOIN_TABLES[1]} c ON {join_condition_2}
    LEFT JOIN pg_db.{JOIN_TABLES[2]} d ON {join_condition_3}
    """
    
    print(f"   Parent: {PARENT_TABLE}")
    print(f"   Joins:  {', '.join(JOIN_TABLES)}")
    print(f"   Keys:   {', '.join(JOIN_KEYS)}")
    
    # ========== EXECUTE JOIN ==========
    log_step("Menjalankan LEFT JOIN di DuckDB")
    duck_conn.execute(f"CREATE OR REPLACE TEMP VIEW joined AS {join_query}")
    
    row_count = duck_conn.execute("SELECT COUNT(*) FROM joined").fetchone()[0]
    print(f"   ✓ Join selesai | {row_count:,} baris")
    
    # Get column info
    col_info = duck_conn.execute("DESCRIBE joined").fetchall()
    column_names = [col[0] for col in col_info]
    print(f"   ✓ Total kolom: {len(column_names)}")
    
    # ========== EXPORT TO CSV ==========
    log_step("Menyimpan hasil ke CSV")
    duck_conn.execute(f"COPY joined TO '{OUTPUT_FILE}' (HEADER, DELIMITER ',');")
    print(f"   ✓ Disimpan ke: {OUTPUT_FILE}")
    
    # Close DuckDB
    duck_conn.close()
    duck_conn = None
    
    # ========== CREATE TABLE IN POSTGRESQL ==========
    log_step(f"Membuat tabel '{OUTPUT_TABLE}' di PostgreSQL")
    
    pg_conn = psycopg2.connect(
        host=HOST,
        user=USER,
        password=PASSWORD,
        dbname=DBNAME,
        port=PORT
    )
    pg_cursor = pg_conn.cursor()
    
    # Drop existing table
    pg_cursor.execute(f"DROP TABLE IF EXISTS {OUTPUT_TABLE} CASCADE;")
    pg_conn.commit()
    print(f"   ✓ Tabel lama dihapus (jika ada)")
    
    # Map DuckDB types to PostgreSQL
    def duck_to_pg_type(dtype):
        dtype_upper = dtype.upper()
        if 'INT' in dtype_upper or 'BIGINT' in dtype_upper:
            return 'BIGINT'
        elif 'DOUBLE' in dtype_upper or 'FLOAT' in dtype_upper or 'DECIMAL' in dtype_upper:
            return 'NUMERIC'
        elif 'BOOL' in dtype_upper:
            return 'BOOLEAN'
        elif 'DATE' in dtype_upper and 'TIME' not in dtype_upper:
            return 'DATE'
        elif 'TIMESTAMP' in dtype_upper:
            return 'TIMESTAMP'
        else:
            return 'TEXT'
    
    # Create table with proper types
    create_sql = f"CREATE TABLE {OUTPUT_TABLE} (\n    id SERIAL PRIMARY KEY,\n"
    
    # Reopen DuckDB to get column types
    temp_duck = duckdb.connect(":memory:")
    temp_duck.execute("INSTALL postgres_scanner;")
    temp_duck.execute("LOAD postgres_scanner;")
    temp_duck.execute(attach_sql)
    temp_duck.execute(f"CREATE TEMP VIEW joined AS {join_query}")
    col_info = temp_duck.execute("DESCRIBE joined").fetchall()
    temp_duck.close()
    
    col_defs = []
    for col_name, col_type, *_ in col_info:
        pg_type = duck_to_pg_type(col_type)
        col_defs.append(f"    {col_name} {pg_type}")
    
    create_sql += ",\n".join(col_defs) + "\n);"
    
    pg_cursor.execute(create_sql)
    pg_conn.commit()
    print(f"   ✓ Tabel '{OUTPUT_TABLE}' berhasil dibuat")
    
    # ========== COPY DATA FROM CSV ==========
    log_step("Menyalin data dari CSV ke PostgreSQL")
    
    copy_sql = f"COPY {OUTPUT_TABLE} ({', '.join(column_names)}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
    
    with open(OUTPUT_FILE, 'r', encoding='utf-8') as csv_file:
        pg_cursor.copy_expert(copy_sql, csv_file)
    
    pg_conn.commit()
    print(f"   ✓ {row_count:,} baris berhasil dimuat ke '{OUTPUT_TABLE}'")
    
    # ========== SUMMARY ==========
    print("\n" + "=" * 70)
    print("✅ SELESAI!")
    print("=" * 70)
    print(f"📊 Ringkasan:")
    print(f"   Parent table:    {PARENT_TABLE}")
    print(f"   Join tables:     {', '.join(JOIN_TABLES)}")
    print(f"   Join keys:       {', '.join(JOIN_KEYS)}")
    print(f"   Total baris:     {row_count:,}")
    print(f"   Total kolom:     {len(column_names)}")
    print(f"\n📁 Output:")
    print(f"   CSV:             {OUTPUT_FILE}")
    print(f"   PostgreSQL:      {OUTPUT_TABLE}")
    print("=" * 70)
    
except Exception as e:
    print(f"\n✗ ERROR: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
    
finally:
    if duck_conn is not None:
        try:
            duck_conn.close()
        except:
            pass
    if pg_conn is not None:
        try:
            pg_cursor.close()
            pg_conn.close()
        except:
            pass
