import psycopg2
import sys

# Database configuration
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

TABLE = "data_import_val_bps"

print("=" * 60)
print("RENAME COLUMN - TABLE data_import_val_bps")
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
    # ========== RENAME COLUMN ==========
    print(f"\n🔄 Mengubah nama kolom 'hs06' menjadi 'kode_hs'...")
    rename_sql = f"ALTER TABLE {TABLE} RENAME COLUMN hs06 TO kode_hs;"
    cursor.execute(rename_sql)
    conn.commit()
    print("✓ Kolom 'hs06' berhasil direname menjadi 'kode_hs'")
    
    # ========== VERIFY CHANGES ==========
    print(f"\n🔄 Verifikasi perubahan...")
    cursor.execute(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name = '{TABLE}' ORDER BY ordinal_position;")
    columns_info = cursor.fetchall()
    
    print(f"\n📋 Kolom yang relevan di tabel '{TABLE}':")
    print("-" * 60)
    for col_name, col_type in columns_info:
        if col_name == 'hs06':
            print(f"  {col_name:20} | {col_type:20} ✓")
        elif 'hs' in col_name or 'kode' in col_name:
            print(f"  {col_name:20} | {col_type:20}")
    
    print("\n" + "=" * 60)
    print("✅ SELESAI! Kolom berhasil direname dari 'kode_hs' menjadi 'hs06'")
    print("=" * 60)
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    conn.rollback()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()
