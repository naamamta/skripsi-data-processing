import psycopg2
import sys

HOST = "ap-southeast-2.sql.xata.sh"
USER = "fplm7j"
DBNAME = "data-naam"
PASSWORD = "xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2"
PORT = 5432

print("=" * 60)
print("LEFT JOIN - data_exim_complete ⬅️ ntm_simplified")
print("(Server-side processing)")
print("=" * 60)

try:
    conn = psycopg2.connect(
        host=HOST, user=USER, password=PASSWORD, 
        dbname=DBNAME, port=PORT
    )
    cursor = conn.cursor()
    print("✓ Koneksi berhasil")
    
    print("\n🔄 Drop tabel lama (jika ada)...")
    cursor.execute("DROP TABLE IF EXISTS data_lengkap_imp_val CASCADE;")
    conn.commit()
    print("✓ Done")
    
    print("\n🔄 Melakukan LEFT JOIN di server...")
    query = """
    CREATE TABLE data_lengkap_imp_val AS
    SELECT 
        a.*,
        b.hs22,
        b.hs22_desc,
        b.trf,
        b.d_ntm,
        b.d_sps,
        b.d_tbt
    FROM data_exim_complete a
    LEFT JOIN ntm_simplified b
    ON a.hs06 = b.hs06 
    AND a.year = b.year 
    AND a.month = b.month;
    """
    cursor.execute(query)
    conn.commit()
    print("✓ LEFT JOIN selesai")
    
    print("\n🔄 Verifikasi hasil...")
    cursor.execute("SELECT COUNT(*) FROM data_lengkap_imp_val;")
    total_rows = cursor.fetchone()[0]
    print(f"✓ Total baris: {total_rows:,}")
    
    cursor.execute("SELECT COUNT(DISTINCT hs06) FROM data_lengkap_imp_val;")
    unique_hs06 = cursor.fetchone()[0]
    print(f"✓ Unique hs06: {unique_hs06:,}")
    
    print("\n✅ SELESAI!")
    
except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
finally:
    cursor.close()
    conn.close()