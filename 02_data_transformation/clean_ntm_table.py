import psycopg2
import sys

# Database configuration
HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

TABLE = "ntm"

print("=" * 60)
print("CLEANING DATA - TABLE NTM")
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
    # ========== FIND ALL VIEWS WITH NAME 'ntm' ==========
    print(f"\n🔄 Mencari semua views bernama '{TABLE}' di semua schema...")
    cursor.execute("""
    SELECT 
        schemaname,
        viewname
    FROM pg_views
    WHERE viewname = 'ntm';
    """)
    views = cursor.fetchall()
    
    if views:
        print(f"  Ditemukan {len(views)} view(s):")
        for schema, view_name in views:
            print(f"    - {schema}.{view_name}")
        
        # ========== DROP VIEWS ==========
        print(f"\n🔄 Menghapus views...")
        for schema, view_name in views:
            try:
                full_view_name = f'"{schema}"."{view_name}"'
                drop_sql = f"DROP VIEW {full_view_name} CASCADE;"
                print(f"  Executing: {drop_sql}")
                cursor.execute(drop_sql)
                conn.commit()
                print(f"  ✓ View {full_view_name} berhasil dihapus")
            except Exception as e:
                print(f"  ✗ Error: {e}")
                conn.rollback()
    else:
        print("  Tidak ada view bernama 'ntm' ditemukan")
    
    # Double check - cari di pg_class
    print(f"\n🔄 Double check dengan pg_class...")
    cursor.execute("""
    SELECT 
        n.nspname as schema_name,
        c.relname as view_name
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind = 'v'
    AND c.relname = 'ntm';
    """)
    views2 = cursor.fetchall()
    
    if views2:
        print(f"  Ditemukan {len(views2)} view(s) tambahan:")
        for schema, view_name in views2:
            print(f"    - {schema}.{view_name}")
            try:
                full_view_name = f'"{schema}"."{view_name}"'
                cursor.execute(f"DROP VIEW {full_view_name} CASCADE;")
                conn.commit()
                print(f"  ✓ View {full_view_name} berhasil dihapus")
            except Exception as e:
                print(f"  ✗ Error: {e}")
                conn.rollback()
    
    # ========== CHANGE COLUMN TYPE ==========
    print(f"\n🔄 Mengubah tipe data kolom 'hs06' dari INT menjadi VARCHAR...")
    alter_type_sql = f"ALTER TABLE {TABLE} ALTER COLUMN hs06 TYPE VARCHAR USING hs06::text;"
    cursor.execute(alter_type_sql)
    conn.commit()
    print("✓ Tipe data kolom 'hs06' berhasil diubah menjadi VARCHAR")
    
    # ========== RENAME COLUMNS ==========
    print(f"\n🔄 Mengubah nama kolom 'year' menjadi 'tahun'...")
    rename_year_sql = f"ALTER TABLE {TABLE} RENAME COLUMN year TO tahun;"
    cursor.execute(rename_year_sql)
    conn.commit()
    print("✓ Kolom 'year' berhasil direname menjadi 'tahun'")
    
    print(f"\n🔄 Mengubah nama kolom 'month' menjadi 'bulan'...")
    rename_month_sql = f"ALTER TABLE {TABLE} RENAME COLUMN month TO bulan;"
    cursor.execute(rename_month_sql)
    conn.commit()
    print("✓ Kolom 'month' berhasil direname menjadi 'bulan'")
    
    # ========== VERIFY CHANGES ==========
    print(f"\n🔄 Verifikasi perubahan...")
    cursor.execute(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name = '{TABLE}' ORDER BY ordinal_position;")
    columns_info = cursor.fetchall()
    
    print(f"\n📋 Struktur tabel '{TABLE}' setelah perubahan:")
    print("-" * 60)
    for col_name, col_type in columns_info:
        if col_name in ['hs06', 'tahun', 'bulan']:
            print(f"  {col_name:20} | {col_type:20} ✓")
        else:
            print(f"  {col_name:20} | {col_type:20}")
    
    print("\n" + "=" * 60)
    print("✅ SELESAI! Semua perubahan berhasil diterapkan")
    print("=" * 60)
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    conn.rollback()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()
