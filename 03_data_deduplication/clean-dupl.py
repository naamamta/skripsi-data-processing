import psycopg2
import sys

HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

TABLE = "data_lengkap_imp_val"

print("=" * 60)
print(f"REMOVE DUPLICATES - {TABLE} (DISTINCT ON)")
print("=" * 60)

try:
    conn = psycopg2.connect(
        host=HOST, user=USER, password=PASSWORD, 
        dbname=DBNAME, port=PORT
    )
    cursor = conn.cursor()
    print("✓ Koneksi berhasil")
    
    print(f"\n🔄 Mengambil daftar kolom...")
    cursor.execute(f"""
    SELECT column_name 
    FROM information_schema.columns 
    WHERE table_name = '{TABLE}'
    ORDER BY ordinal_position;
    """)
    columns = [row[0] for row in cursor.fetchall()]
    columns_str = ", ".join(columns)
    print(f"✓ Total kolom: {len(columns)}")
    
    print(f"\n🔄 Hitung jumlah baris sebelum...")
    cursor.execute(f"SELECT COUNT(*) FROM {TABLE};")
    before = cursor.fetchone()[0]
    print(f"✓ Total baris: {before:,}")
    
    print(f"\n🔄 Membuat tabel baru dengan DISTINCT ON...")
    cursor.execute(f"""
    CREATE TABLE {TABLE}_new AS
    SELECT DISTINCT ON ({columns_str}) *
    FROM {TABLE}
    ORDER BY {columns_str}, ctid;
    """)
    conn.commit()
    print("✓ Tabel baru dibuat")
    
    print(f"\n🔄 Verifikasi tabel baru...")
    cursor.execute(f"SELECT COUNT(*) FROM {TABLE}_new;")
    after = cursor.fetchone()[0]
    print(f"✓ Total baris di tabel baru: {after:,}")
    
    if after == 0:
        raise Exception("❌ Tabel baru kosong! Proses dibatalkan.")
    
    # print(f"\n🔄 Menghapus tabel lama...")
    # cursor.execute(f"DROP TABLE {TABLE};")
    # conn.commit()
    # print("✓ Tabel lama dihapus")
    
    # print(f"\n🔄 Rename tabel baru...")
    # cursor.execute(f"ALTER TABLE {TABLE}_new RENAME TO {TABLE};")
    # conn.commit()
    # print("✓ Tabel direname")
    
    duplicates = before - after
    print(f"\n📊 Summary:")
    print(f"   Sebelum: {before:,}")
    print(f"   Sesudah: {after:,}")
    print(f"   Dihapus: {duplicates:,}")
    if before > 0:
        print(f"   Reduction: {(duplicates/before*100):.2f}%")
    print(f"\n✅ SELESAI!")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    print("⚠️  Tabel original tetap aman (belum dihapus)")
    conn.rollback()
    import traceback
    traceback.print_exc()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()


"""
DB_CONFIG = {
    "host": "ap-southeast-2.sql.xata.sh",
    "port": 5432,
    "dbname": "data-naam",
    "user": "fplm7j",
    "password": "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
}







"""