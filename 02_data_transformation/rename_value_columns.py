import psycopg2
import sys

# Database configuration
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

# Mapping tabel lama -> kolom baru
TABLE_MAPPINGS = {
    "data_import_val_bps": "nilai_import_usd",
    "data_export_val_bps": "nilai_export_usd",
    "data_import_qty_bps": "nilai_import_kg",
    "data_export_qty_bps": "nilai_export_kg"
}

print("=" * 60)
print("RENAME COLUMN 'value' - MULTIPLE TABLES")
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
    # ========== PROCESS EACH TABLE ==========
    for table_num, (TABLE, NEW_COLUMN_NAME) in enumerate(TABLE_MAPPINGS.items(), 1):
        print(f"\n{'=' * 60}")
        print(f"[{table_num}/{len(TABLE_MAPPINGS)}] Memproses tabel: {TABLE}")
        print(f"{'=' * 60}")
        
        # ========== CHECK IF COLUMN EXISTS ==========
        print(f"\n🔄 Mengecek kolom 'value'...")
        cursor.execute(f"""
        SELECT column_name FROM information_schema.columns 
        WHERE table_name = '{TABLE}' AND column_name = 'value'
        """)
        
        if not cursor.fetchone():
            print(f"  ⚠ Kolom 'value' tidak ditemukan di tabel '{TABLE}', skip...")
            continue
        
        print(f"  ✓ Kolom 'value' ditemukan")
        
        # ========== RENAME COLUMN ==========
        print(f"\n🔄 Mengubah nama kolom 'value' menjadi '{NEW_COLUMN_NAME}'...")
        
        rename_sql = f"ALTER TABLE {TABLE} RENAME COLUMN value TO {NEW_COLUMN_NAME};"
        cursor.execute(rename_sql)
        conn.commit()
        print(f"  ✓ Kolom berhasil direname menjadi '{NEW_COLUMN_NAME}'")
        
        # ========== VERIFY CHANGES ==========
        print(f"\n🔄 Verifikasi perubahan...")
        cursor.execute(f"""
        SELECT column_name, data_type 
        FROM information_schema.columns 
        WHERE table_name = '{TABLE}' 
        ORDER BY ordinal_position
        """)
        
        columns_info = cursor.fetchall()
        
        print(f"\n📋 Kolom-kolom di tabel '{TABLE}':")
        print("-" * 60)
        for col_name, col_type in columns_info:
            if col_name == NEW_COLUMN_NAME:
                print(f"  {col_name:25} | {col_type:20} ✓ (RENAMED)")
            elif col_name in ['hs06', 'tahun', 'bulan', 'hs10']:
                print(f"  {col_name:25} | {col_type:20}")
    
    print(f"\n{'=' * 60}")
    print(f"✅ SELESAI! Semua kolom 'value' berhasil direname")
    print(f"{'=' * 60}")
    print(f"\n📋 Ringkasan perubahan:")
    print("-" * 60)
    for table, new_name in TABLE_MAPPINGS.items():
        print(f"  {table:30} → {new_name}")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    conn.rollback()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()
