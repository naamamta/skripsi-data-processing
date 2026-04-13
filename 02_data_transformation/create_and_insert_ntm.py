import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import sys

# Database configuration
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

# File configuration
INPUT_FILE = r"D:\LULUS UI\codes\data export\NTM_HS_Panel_smaller.csv"
TABLE = "ntm"
BATCH_SIZE = 5_000  # Gunakan batch kecil untuk menghindari limitasi

print("=" * 60)
print("CREATE TABLE & INSERT DATA - NTM")
print("=" * 60)

# Baca file CSV
print(f"\n🔄 Membaca file: {INPUT_FILE}")
df = pd.read_csv(INPUT_FILE)
print(f"✓ Total baris: {len(df)}")
print(f"✓ Kolom: {list(df.columns)}")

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

# ========== CREATE TABLE ==========
print(f"\n🔄 Membuat tabel '{TABLE}'...")

# Mapping tipe data Python ke PostgreSQL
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
create_table_sql = f"CREATE TABLE IF NOT EXISTS {TABLE} (\n"
create_table_sql += "    id SERIAL PRIMARY KEY,\n"

column_defs = []
for col in df.columns:
    pg_type = get_postgres_type(df[col].dtype)
    column_defs.append(f"    {col} {pg_type}")

create_table_sql += ",\n".join(column_defs)
create_table_sql += "\n);"

print(create_table_sql)

try:
    cursor.execute(create_table_sql)
    conn.commit()
    print(f"✓ Tabel '{TABLE}' berhasil dibuat (atau sudah ada)")
except Exception as e:
    print(f"✗ Error saat membuat tabel: {e}")
    conn.rollback()
    sys.exit(1)

# ========== INSERT DATA ==========
print(f"\n🔄 Mulai insert data dengan batch size {BATCH_SIZE}...")

columns = list(df.columns)
columns_str = ", ".join(columns)

try:
    total_inserted = 0
    total_batches = (len(df) + BATCH_SIZE - 1) // BATCH_SIZE
    
    for batch_num, i in enumerate(range(0, len(df), BATCH_SIZE), 1):
        batch = df.iloc[i:i+BATCH_SIZE]
        
        # Convert DataFrame to list of tuples
        data = [tuple(row) for row in batch.values]
        
        # Create query dengan template untuk execute_values
        placeholders = "(" + ", ".join(["%s"] * len(columns)) + ")"
        query = f"INSERT INTO {TABLE} ({columns_str}) VALUES %s"
        
        try:
            execute_values(cursor, query, data, template=placeholders, page_size=500)
            conn.commit()
            total_inserted += len(batch)
            progress = (total_inserted / len(df)) * 100
            print(f"[{batch_num}/{total_batches}] ✓ {total_inserted}/{len(df)} baris ({progress:.1f}%)")
        except Exception as e:
            conn.rollback()
            print(f"✗ Error pada batch {batch_num}: {e}")
            raise
    
    print(f"\n{'=' * 60}")
    print(f"✅ SELESAI! Total {total_inserted} baris berhasil diinsert")
    print(f"✅ Tabel: {TABLE}")
    print(f"{'=' * 60}")
    
except Exception as e:
    print(f"\n✗ Error fatal: {e}")
    conn.rollback()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()
