* import data
use "C:\Users\user\Documents\skripsi\code\estimasi kualitas\data_files\data v2\data with gravity\data_with_gravity.dta" ,clear

/* ====================================================================
   ESTIMASI KUALITAS IMPOR INDONESIA
   Based on Galera & Fraga (2024) Methodology
   ==================================================================== */

gen uv = trade_value_usd / trade_value_kg
encode hs06, gen(product_id)
// Log Transformation
gen ln_uv = ln(uv)
gen ln_imp_val = ln(trade_value_usd)
gen ln_dist = ln(dist)
gen ln_gdp_par = ln(gdp_cap)
gen ln_gdp_idn = ln(gdp_cap_idn)

// --------------------------------------------------------------------
// 2. OUTLIER TREATMENT
// --------------------------------------------------------------------
// Kita hapus p05 dan p95 DI DALAM setiap kelompok HS06.
// Disini ngga dihapus nilai percentage secara global. kalau dihapus global, kita akan membuang produk premium.
bysort hs06: egen p05_uv = pctile(uv), p(5)
bysort hs06: egen p95_uv = pctile(uv), p(95)

// Hapus outlier
drop if uv < p05_uv | uv > p95_uv
drop p05_uv p95_uv

// --------------------------------------------------------------------
// 3. SIAPIN VARIABEL DEVIASI (Mean-Differencing)
// --------------------------------------------------------------------
// Sesuai Persamaan (5) di paper, kita butuh deviasi harga dari rata-rata.
// Rata-rata di sini adalah rata-rata harga pasar Indonesia untuk produk HS tersebut di tahun T.
bysort hs06 year: egen mean_ln_uv = mean(ln_uv)
gen dev_ln_uv = ln_uv - mean_ln_uv

// --------------------------------------------------------------------
// 4. PANEL SETUP & INSTRUMENT VARIABLE
// --------------------------------------------------------------------
// Kita butuh Lagged Price sebagai instrumen (Persamaan 4 & 7)
// Karena data panel unik berdasarkan Negara Asal dan Produk (jadi, akan 3 dimensi). Iso3_code disini kode eskpotirnya
egen panel_id = group(iso3_code hs06)
xtset panel_id year

// Generate Lagged Deviation Price (Instrument)
gen lag_dev_ln_uv = L.dev_ln_uv
// gen lag_ln_uv = L.ln_uv

// yang missing jangan dihapus (dari hasil pembuatan lag tadi), tapi tandai sebagai gantinya
// gen estimation_sample = !missing(ln_imp_val, dev_ln_uv, lag_ln_uv, ln_dist)

// --------------------------------------------------------------------
// 5. ESTIMASI FUNGSI PERMINTAAN (Demand Equation) - STEP 1
// --------------------------------------------------------------------
// Tujuan: Mendapatkan elastisitas harga (alpha_3) untuk mengisolasi kualitas.
// Menggunakan IV (2SLS) karena harga endogen.
// Model: ln_import ~ Price_Dev + Distance + Fixed Effects
// Instrument: Lagged Price_Dev

// Note: Kita gunakan reghdfe untuk menyerap Fixed Effects HS06 dan Year dengan cepat, soalnya kalau pakai ivreg tanpa hdfe kurang sesuai untuk dimensi tinggi

// Persamaan (7) dalam paper:
// ivreghdfe ln_imp_val (dev_ln_uv = lag_dev_ln_uv) ln_dist, ///
//     absorb(hs06 year iso3_code) cluster(panel_id) resid

ivreghdfe ln_imp_val (dev_ln_uv = lag_dev_ln_uv) ln_dist contig comcol comlang_etno fta_wto ln_gdp_par, ///
    absorb(product_id#year) cluster(panel_id) resid first
estimate store model_lsdv

// Simpan koefisien penting
scalar coef_price = _b[dev_ln_uv] // Ini adalah alpha_3 (sigma * gamma / zeta)
scalar coef_dist  = _b[ln_dist]   // Ini adalah alpha_1

// Prediksi Residu (Epsilon)
// Residu ini mengandung informasi kualitas yang tidak dijelaskan oleh harga dan jarak
predict resid_demand, resid

// --------------------------------------------------------------------
// 6. EKSTRAKSI KUALITAS "KOTOR" (Raw Quality)
// --------------------------------------------------------------------
// Berdasarkan Persamaan (8b) dan logika penyusunan ulang:
// Quality_Raw = Residual + (Koef_Harga * Deviasi_Harga) + (Koef_Jarak * Jarak)
// Kita tambahkan kembali komponen harga dan jarak karena di persamaan permintaan
// komponen ini mengurangi kuantitas, tapi tingginya harga/jarak mencerminkan kualitas.

gen raw_quality = resid_demand + (coef_price * dev_ln_uv) + (coef_dist * ln_dist)

// --------------------------------------------------------------------
// 7. AUXILIARY REGRESSION (Pembersihan Bias) - STEP 2
// --------------------------------------------------------------------
// Sesuai Persamaan (9) & (10):
// Kita harus membuang "Composition Bias" (efek jarak).
// Apakah kualitas tinggi karena barangnya bagus, atau karena hanya barang bagus yang dikirim jauh?

reg raw_quality ln_dist

// Simpan komponen-komponennya
scalar aux_intercept = _b[_cons] // Beta_0 (Mean Quality)
predict aux_resid, resid         // Epsilon (Pure Quality Deviation)

// --------------------------------------------------------------------
// 8. KALKULASI KUALITAS FINAL (Adjusted Quality)
// --------------------------------------------------------------------
// Persamaan (10): Quality = Beta_0 + Epsilon
// Ini adalah kualitas yang sudah bersih dari efek jarak dan bias harga.

gen quality_index = aux_intercept + aux_resid

// Normalisasi (Opsional tapi disarankan agar mudah dibaca)
// Membuat rata-rata menjadi 0 dan standar deviasi 1 agar bisa dibandingkan antar produk
bysort hs06: egen mean_q = mean(quality_index)
bysort hs06: egen sd_q = sd(quality_index)
gen normalized_quality = (quality_index - mean_q) / sd_q

// Labeling
label var quality_index "Galera-Fraga Quality Index (Unnormalized)"
label var normalized_quality "Normalized Quality Score (Z-Score)"

// Cek Hasil
sum quality_index normalized_quality

tabstat quality_index, by(status) stat(mean median N)

ppmlhdfe trade_value_usd dev_ln_uv ln_dist contig comcol comlang_etno fta_wto ln_gdp_par, ///
    absorb(product_id#year) cluster(panel_id)
estimate store model_ppml
// ivreghdfe ln_imp_val (dev_ln_uv = lag_dev_ln_uv) ln_dist, ///
//     absorb(year) cluster(panel_id) resid

esttab model_lsdv model_ppml, ///
    cells(b(star fmt(4)) se(par fmt(4))) ///
    stats(N r2_a, labels("Observations" "Adj. R-Squared") fmt(0 3)) ///
    starlevels(* 0.10 ** 0.05 *** 0.01) ///
    legend label ///
    title("Perbandingan Hasil Estimasi LSDV dengan PPMLL") ///
    mtitles("model_lsdv" "model_ppml")

	
	
//	 visualisasikan kualitas menggunakan ismple average

* 1. Simpan kondisi data saat ini agar tidak hilang setelah collapse
preserve

* 2. Hitung rata-rata quality_impor_indo berdasarkan tahun dan status
collapse (mean) mean_quality =  quality_index, by(year status)

* 3. Buat Line Chart
* Kita gunakan syntax 'twoway' untuk menumpuk dua grafik garis dalam satu frame
twoway (line mean_quality year if status == 1, sort lcolor(blue) lpattern(solid)) ///
       (line mean_quality year if status == 0, sort lcolor(red) lpattern(dash)), ///
       legend(order(1 "Status 1" 2 "Status 0") pos(6) rows(1)) ///
       ytitle("Rerata Kualitas Impor (simple avg)") ///
       xtitle("Tahun") ///
       title("Tren Kualitas Impor Indonesia Berdasarkan Status") ///
       scheme(s1mono) // Opsi skema warna agar terlihat bersih (jurnal style)

* 4. Kembalikan data ke bentuk semula
restore



//=============================================================================
//------------------------- BUAT WEIGHTED AVERAGE -----------------------------
//=============================================================================
preserve

// LANGKAH 1: Hitung Rerata Agregat (Dunia) Terlebih Dahulu
// Kita collapse hanya berdasarkan tahun (abaikan status)
// Simpan di memori sementara (tempfile)
collapse (mean) agg_q = quality_index [w=trade_value_usd], by(year)
tempfile aggregate_data
save "`aggregate_data'"

restore
preserve

// LANGKAH 2: Hitung Rerata per Status (Maju vs Berkembang)
collapse (mean) mean_q = quality_index [w=trade_value_usd], by(year status)

// LANGKAH 3: Gabungkan Data Agregat ke Data Status
// Kita tempelkan kolom 'agg_q' ke dataset ini berdasarkan tahun
merge m:1 year using "`aggregate_data'", keep(match master) nogenerate

// LANGKAH 4: Visualisasi 3 Garis
twoway (line mean_q year if status == 1, sort lcolor(navy) lwidth(medthick)) ///
       (line mean_q year if status == 0, sort lcolor(maroon) lpattern(dash) lwidth(medthick)) ///
       (line agg_q year, sort lcolor(gs4) lpattern(solid) lwidth(thick)), ///
       legend(order(1 "Negara Maju" 2 "Negara Berkembang" 3 "Rerata Agregat (Dunia)") pos(6) rows(1)) ///
       ytitle("Indeks Kualitas (Terbobot Nilai Impor)") ///
       xtitle("Tahun") ///
       title("Tren Kualitas Impor Pangan Indonesia", size(medium)) ///
       subtitle("Weighted by Import Value", size(small)) ///
       scheme(s1mono)

restore
//=============================================================================

// cek largest drivernya
// Cek Top 5 Negara dengan Rata-rata Kualitas Tertinggi (Weighted by Value)
bysort iso3_code: egen mean_q_country = mean(quality_index)
bysort iso3_code: egen total_import = sum(trade_value_usd)

// Tampilkan
gsort -total_import
list iso3_code status mean_q_country total_import in 1/10


// cek by sector
// Ambil 2 digit HS
gen hs2 = substr(hs06, 1, 2)
encode hs2, generate(hs2_factor)

// Cek rata-rata per sektor
tabstat quality_index, by(hs2) stat(mean)
// Atau regresi sederhana untuk melihat signifikansi
reg quality_index i.status##i.hs2_factor




/* ====================================================================
   FIXING THE RANKING: WEIGHTED AVERAGE & VOLUME THRESHOLD
   ==================================================================== */

// 1. Hitung Total Volume Per Negara (Untuk Filter)
bysort country: egen total_trade_all_years = sum(trade_value_usd)

// 2. Filter Negara Kecil (Opsional tapi Disarankan)
// Buang negara yang total ekspornya ke RI selama periode sampel < $1 Juta (misal)
// Agar "Small Exporter Bias" hilang.
gen is_major_partner = (total_trade_all_years > 1000000)

// 3. Collapse dengan Bobot (Weighted Mean)
// Kita hitung rata-rata kualitas, tapi dibobot dengan Nilai Impor
preserve

// Hanya ambil negara partner dagang yang cukup signifikan
keep if is_major_partner == 1 

// Rata-rata terbobot per negara
collapse (mean) mean_quality_w = quality_index [w=trade_value_usd], by(country)

// Ranking Ulang
gsort -mean_quality_w

// Tampilkan Top 10 Baru
list country mean_quality_w in 1/10

// 4. Buat Grafik Baru
graph bar (mean) mean_quality_w in 1/10, over(country, sort(1) descending label(angle(45))) ///
    title("Top 10 Negara dengan Kualitas Impor Tertinggi (Weighted)") ///
    subtitle("Agri-Food Sector (Major Partners Only)") ///
    ytitle("Quality Index (Import-Weighted)")

restore


// 1. Jalankan regresi untuk menyimpan koefisien
// 1. Hitung korelasi
corr raw_quality ln_dist
local r_val : display %5.4f r(rho)

// 2. Jalankan regresi untuk mendapatkan koefisien slope (beta)
reg raw_quality ln_dist
local b_val : display %5.4f _b[ln_dist]

// 3. Buat grafik gabungan
twoway (scatter raw_quality ln_dist, mcolor(gs12%50) msize(tiny)) ///
       (lfit raw_quality ln_dist, lcolor(red) lwidth(medthick)), ///
       title("Scatter Plot: Raw Quality vs Log Distance") ///
       note("Correlation (r) = `r_val'" "Regression Coeff (beta) = `b_val'") ///
       legend(order(1 "Observations" 2 "Linear Trend"))


// ============================================================================
regress quality_index ln_dist

* Format Scientific: Contoh hasil akan menjadi "1.2500e-04"
local slope : display %10.4e _b[ln_dist]

twoway (scatter quality_index ln_dist, mcolor(navy%30)) ///
       (lfit quality_index ln_dist, lcolor(red)), ///
       note("Slope: `slope'")