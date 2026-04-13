import pandas as pd

# Tentukan file input
INPUT_FILE = r"D:\LULUS UI\codes\data export\NTM_HS_Panel_smaller.csv"
OUTPUT_FILE = r"D:\LULUS UI\codes\data export\chunk_2.csv"

# Baca data mulai dari baris 1875148 (dengan header tetap)
# Parameter skiprows skip baris data, tapi header (baris pertama) tetap dibaca otomatis
# skiprows menggunakan 0-based indexing, jadi baris 1875148 adalah index 1875147
df = pd.read_csv(INPUT_FILE, skiprows=range(1, 1875148))

# Simpan ke file baru
df.to_csv(OUTPUT_FILE, index=False)

print(f"✓ Data berhasil diambil dari baris 1875148")
print(f"✓ Total baris yang disimpan: {len(df)}")
print(f"✓ File disimpan ke: {OUTPUT_FILE}")
