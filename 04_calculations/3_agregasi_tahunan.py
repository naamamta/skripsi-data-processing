import psycopg2
import os
from dotenv import load_dotenv
import time

# Load environment variables
load_dotenv()

def create_aggregated_table():
    conn = None
    try:
        # Connect to database
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST'),
            database=os.getenv('DB_DATABASE'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD'),
            port=os.getenv('DB_PORT')
        )
        conn.autocommit = False
        cursor = conn.cursor()

        print("=" * 70)
        print("AGREGASI DATA TAHUNAN (DATA_BERSIH)")
        print("=" * 70)

        start_time = time.time()

        # Step 1: Drop table if exists
        print("\n🔄 Menghapus tabel 'data_bersih' jika ada...")
        cursor.execute("DROP TABLE IF EXISTS data_bersih;")
        conn.commit()
        print("✓ Tabel lama dihapus.")

        # Step 2: Create table with aggregation
        print("\n🔄 Membuat tabel 'data_bersih' dengan agregasi...")
        print("   Grouping by: hs06, country, iso3_code, iso3_txt, year")
        print("   Aggregating: nilai_impor/expor (SUM), cr_sps/tbt_yr (AVG), trf (AVG)")
        
        query = """
        CREATE TABLE data_bersih AS
        SELECT
            hs06,
            country,
            iso3_code,
            iso3_txt,
            year,
            SUM(nilai_impor_usd) AS nilai_impor_usd,
            SUM(nilai_impor_kg) AS nilai_impor_kg,
            SUM(nilai_expor_usd) AS nilai_expor_usd,
            SUM(nilai_expor_kg) AS nilai_expor_kg,
            AVG(cr_sps_yr) AS cr_sps_yr,
            AVG(cr_tbt_yr) AS cr_tbt_yr,
            AVG(trf) AS trf
        FROM data_unique_exim
        GROUP BY hs06, country, iso3_code, iso3_txt, year;
        """
        
        cursor.execute(query)
        conn.commit()

        # Step 2.1: Add ID column
        print("\n🔄 Menambahkan kolom ID (Primary Key)...")
        cursor.execute("ALTER TABLE data_bersih ADD COLUMN id SERIAL PRIMARY KEY;")
        conn.commit()
        print("✓ Kolom ID berhasil ditambahkan.")
        
        # Get row count
        cursor.execute("SELECT COUNT(*) FROM data_bersih;")
        row_count = cursor.fetchone()[0]
        
        end_time = time.time()
        duration = end_time - start_time

        print(f"✓ Tabel 'data_bersih' berhasil dibuat.")
        print(f"✓ Total baris: {row_count:,}")
        print(f"✓ Waktu eksekusi: {duration:.2f} detik")

        # Step 3: Create Indexes (Optional but recommended)
        print("\n🔄 Membuat index...")
        cursor.execute("CREATE INDEX idx_data_bersih_hs06 ON data_bersih(hs06);")
        cursor.execute("CREATE INDEX idx_data_bersih_country ON data_bersih(country);")
        cursor.execute("CREATE INDEX idx_data_bersih_year ON data_bersih(year);")
        conn.commit()
        print("✓ Index berhasil dibuat.")

        print("\n" + "=" * 70)
        print("✅ PROSES SELESAI!")
        print("=" * 70)

    except Exception as e:
        if conn:
            conn.rollback()
        print(f"\n❌ Error: {e}")
        raise
    finally:
        if conn:
            cursor.close()
            conn.close()

if __name__ == "__main__":
    create_aggregated_table()
