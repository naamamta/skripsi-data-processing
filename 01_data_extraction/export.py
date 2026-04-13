# pip install psycopg2-binary python-dotenv
import os
import math
import csv
import psycopg2
from dotenv import load_dotenv

load_dotenv()

HOST = os.getenv("DB_HOST")
USER = os.getenv("DB_USER")
DBNAME = os.getenv("DB_NAME")
PASSWORD = os.getenv("DB_PASSWORD")
PORT = int(os.getenv("DB_PORT", 5432))



TABLE  = "data_bersih"
PK     = "id"          # <-- GANTI ke kolom urut yang deterministik (id/timestamp dsb.)
BATCH  = 100_000
OUTDIR = r"D:\LULUS UI\codes\data export\data_files\data_bersih\mentahan"

# CSV options
CSV_NEWLINE     = ""
CSV_ENCODING    = "utf-8"
CSV_LINE_ENDING = "\n"
CSV_QUOTE       = csv.QUOTE_MINIMAL

# fetch tuning
ARRAY_SIZE = 100_000  # rows per fetch

# ========= PREP =========
os.makedirs(OUTDIR, exist_ok=True)
combined_tmp = os.path.join(OUTDIR, f"{TABLE}_ALL.tmp.csv")
combined_out = os.path.join(OUTDIR, f"{TABLE}_ALL.csv")

conn = psycopg2.connect(
    host=HOST, user=USER, password=PASSWORD, dbname=DBNAME, port=PORT
)
# IMPORTANT: server-side cursor requires an active transaction
conn.autocommit = False
root = conn.cursor()

# (opsional) set batas waktu biar gak menggantung selamanya
root.execute("SET statement_timeout = '2h'")

# Hitung total rows & batches
root.execute(f"SELECT COUNT(*) FROM {TABLE}")
total_rows = root.fetchone()[0]
total_batches = max(1, math.ceil(total_rows / BATCH))
print(f"Total rows: {total_rows} | Total batches (@{BATCH}): {total_batches}")

# Ambil nama kolom sekali
root.execute(f"SELECT * FROM {TABLE} LIMIT 0")
columns = [d[0] for d in root.description]
conn.commit()  # commit transaksi ringan ini

# Siapkan file gabungan
with open(combined_tmp, "w", newline=CSV_NEWLINE, encoding=CSV_ENCODING) as cf:
    comb_writer = csv.writer(cf, lineterminator=CSV_LINE_ENDING, quoting=CSV_QUOTE)
    comb_writer.writerow(columns)  # header sekali untuk gabungan

    for b in range(1, total_batches + 1):
        start = (b - 1) * BATCH + 1
        end   = b * BATCH
        part_name = f"part_{b:04d}.csv"
        part_path = os.path.join(OUTDIR, part_name)
        print(f"[{b}/{total_batches}] rows {start}..{end} → {part_path}")

        # Mulai transaksi baru untuk batch ini
        # (psycopg2 otomatis memulai txn saat ada execute pertama)
        named = conn.cursor(name=f"csr_batch_{b}")  # server-side cursor
        named.itersize = ARRAY_SIZE

        # Buat daftar kolom tanpa 'rn' untuk SELECT
        cols_to_select = ", ".join([f'"{c}"' for c in columns])
        
        query = f"""
        WITH numbered AS (
          SELECT *, ROW_NUMBER() OVER (ORDER BY {PK}) AS rn
          FROM {TABLE}
        )
        SELECT {cols_to_select}
        FROM numbered
        WHERE rn BETWEEN {start} AND {end}
        ORDER BY rn
        """
        named.execute(query)

        # Tulis part (header hanya di part pertama)
        with open(part_path, "w", newline=CSV_NEWLINE, encoding=CSV_ENCODING) as pf:
            part_writer = csv.writer(pf, lineterminator=CSV_LINE_ENDING, quoting=CSV_QUOTE)
            if b == 1:
                part_writer.writerow(columns)

            while True:
                rows = named.fetchmany(ARRAY_SIZE)
                if not rows:
                    break
                part_writer.writerows(rows)
                comb_writer.writerows(rows)

        named.close()
        conn.commit()  # akhiri transaksi batch ini

# Rename gabungan .tmp → .csv setelah sukses
os.replace(combined_tmp, combined_out)
print(f"Selesai.\nGabungan: {combined_out}\nParts: {OUTDIR}\\part_*.csv")

root.close()
conn.close()