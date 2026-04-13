import psycopg2
import sys

# Database configuration
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

# Tables yang akan diupdate
TABLES = [
    "data_import_val_bps",
    "data_export_val_bps",
    "data_import_qty_bps",
    "data_export_qty_bps"
]

print("=" * 60)
print("CREATE COLUMN hs06 FROM kode_hs - MULTIPLE TABLES")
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
    for table_num, TABLE in enumerate(TABLES, 1):
        print(f"\n{'=' * 60}")
        print(f"[{table_num}/{len(TABLES)}] Memproses tabel: {TABLE}")
        print(f"{'=' * 60}")
        
        # ========== ADD COLUMN hs06 ==========
        print(f"\n🔄 Menambahkan kolom 'hs06' (VARCHAR)...")
        
        # Check if column exists
        cursor.execute(f"""
        SELECT column_name FROM information_schema.columns 
        WHERE table_name = '{TABLE}' AND column_name = 'hs06'
        """)
        
        if cursor.fetchone():
            print("  ⚠ Kolom 'hs06' sudah ada, akan didrop terlebih dahulu...")
            cursor.execute(f"ALTER TABLE {TABLE} DROP COLUMN hs06;")
            conn.commit()
            print("  ✓ Kolom 'hs06' berhasil dihapus")
        
        # Add column
        cursor.execute(f"ALTER TABLE {TABLE} ADD COLUMN hs06 VARCHAR;")
        conn.commit()
        print("  ✓ Kolom 'hs06' (VARCHAR) berhasil ditambahkan")
        
        # ========== UPDATE COLUMN hs06 ==========
        print(f"\n🔄 Mengisi kolom 'hs06' dari 6 karakter pertama 'kode_hs' (sebagai string)...")
        
        update_sql = f"""
        UPDATE {TABLE}
        SET hs06 = SUBSTRING(CAST(kode_hs AS VARCHAR), 1, 6)
        WHERE kode_hs IS NOT NULL
        """
        
        cursor.execute(update_sql)
        rows_updated = cursor.rowcount
        conn.commit()
        print(f"  ✓ {rows_updated} baris berhasil diupdate")
        
        # ========== VERIFY RESULTS ==========
        print(f"\n🔄 Verifikasi hasil...")
        
        # Check sample data
        cursor.execute(f"""
        SELECT kode_hs, hs06, 
               CAST(kode_hs AS VARCHAR) as kode_hs_str,
               LENGTH(hs06) as hs06_length
        FROM {TABLE}
        WHERE hs06 IS NOT NULL
        LIMIT 5
        """)
        
        samples = cursor.fetchall()
        print(f"\n📋 Sample data (5 baris):")
        print("-" * 80)
        print(f"{'kode_hs':<15} | {'kode_hs (str)':<15} | {'hs06 (6 chr)':<15} | {'Length':<8}")
        print("-" * 80)
        
        for kode_hs, hs06, kode_hs_str, hs06_len in samples:
            print(f"{str(kode_hs):<15} | {str(kode_hs_str):<15} | {str(hs06):<15} | {str(hs06_len):<8}")
        
        # Check statistics
        cursor.execute(f"""
        SELECT 
            COUNT(*) as total_rows,
            COUNT(hs06) as hs06_filled,
            COUNT(CASE WHEN hs06 IS NULL THEN 1 END) as hs06_null,
            MIN(LENGTH(hs06)) as min_length,
            MAX(LENGTH(hs06)) as max_length
        FROM {TABLE}
        """)
        
        stats = cursor.fetchone()
        total, filled, null_count, min_len, max_len = stats
        
        print(f"\n📊 Statistik '{TABLE}':")
        print("-" * 60)
        print(f"  Total baris:          {total}")
        print(f"  Kolom hs06 terisi:    {filled}")
        print(f"  Kolom hs06 NULL:      {null_count}")
        if min_len:
            print(f"  Min length (hs06):    {min_len}")
            print(f"  Max length (hs06):    {max_len}")
    
    print(f"\n{'=' * 60}")
    print(f"✅ SELESAI! Kolom 'hs06' berhasil ditambahkan ke semua {len(TABLES)} tabel")
    print(f"{'=' * 60}")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    conn.rollback()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()
