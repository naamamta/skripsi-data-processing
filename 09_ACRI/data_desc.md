# Data Description - ACRI Calculation for Indonesia Food Imports

## 📋 Overview

Dokumen ini menjelaskan dataset yang digunakan untuk menghitung **ACRI (Additional Compliance Requirements Indicator)** pada produk pangan yang masuk ke Indonesia sebagai importir.

---

## 🗂️ Sumber Data

### **1. UNCTAD TRAINS Database**

**Dataset Utama:** Non-Tariff Measures (NTMs)

**Source:**
- **Database:** UNCTAD Trade Analysis Information System (TRAINS)
- **Website:** https://trains.unctad.org/
- **Description:** Database global yang berisi informasi tentang Non-Tariff Measures (NTM) yang diterapkan oleh negara-negara di seluruh dunia

**File Location:**
```
D:\LULUS UI\dataset\regulasi dan Ntms\TRAINS ntms\import_sliced_indo.dta
d:\LULUS UI\codes\estimasi kualitas\data_files\trainsNtms\ntms_indonesia.parquet
```

---

## 📊 Struktur Data NTM

### **Kolom-Kolom Penting**

| Kolom | Tipe Data | Deskripsi | Contoh |
|-------|-----------|-----------|--------|
| **Year** | Integer | Tahun data dikumpulkan | 2010, 2015, 2018, 2024 |
| **Reporter** | String | Negara yang menerapkan NTM (ISO3 code) | "IDN", "THA", "SGP" |
| **ReporterISON** | String | ISO numeric code reporter | "360" (Indonesia) |
| **Partner** | String | Negara mitra yang terkena dampak NTM | "IDN", "WLD" (World) |
| **PartnerISON** | String | ISO numeric code partner | "360", "000" (World) |
| **HSNomenclature** | String | Versi Harmonized System | "H4" (HS 2012/2017) |
| **HSCode** | String | Kode produk HS 6-digit | "010121", "020130" |
| **NTMCode** | String | Kode klasifikasi NTM (MAST) | "A31", "B82", "A853" |
| **NTMNomenclature** | String | Versi MAST nomenclature | "M4" |

---

### **Variabel Count NTM**

Dataset UNCTAD TRAINS menyediakan berbagai variabel count untuk mengukur jumlah NTMs:

#### **1. Berdasarkan Cakupan (Coverage)**

| Variabel | Deskripsi | Penggunaan |
|----------|-----------|------------|
| **ntm_all** | Semua NTM (total) | Analisis komprehensif |
| **ntm_FullCoverage** | Full Coverage (cakupan penuh) | NTM yang mencakup seluruh produk |
| **ntm_PartialCoverage** | Partial Coverage (cakupan parsial) | NTM yang hanya sebagian produk |

#### **2. Berdasarkan Horizontal/Non-Horizontal**

| Variabel | Deskripsi | Penggunaan |
|----------|-----------|------------|
| **ntm_nonH** | Non-horizontal measures | Product-specific regulations |
| **ntm_H** | Horizontal measures | Berlaku untuk semua produk |

#### **3. Kombinasi (Recommended untuk ACRI)**

| Variabel | Deskripsi | Rekomendasi |
|----------|-----------|-------------|
| **ntm_FullCov_nonH** ⭐ | Full Coverage + Non-Horizontal | **RECOMMENDED** - Paling akurat untuk ACRI |
| **ntm_FullCov_H** | Full Coverage + Horizontal | Measures umum |
| **ntm_PartialC_nonH** | Partial Coverage + Non-Horizontal | Sebagian produk spesifik |
| **ntm_PartialC_H** | Partial Coverage + Horizontal | Sebagian produk umum |

---

## 🎯 Fokus Penelitian

### **Scope Analysis**

**Importir (Destination):** 🇮🇩 **Indonesia (IDN)**

**Produk:** 🍎 **Produk Pangan** (HS Chapters 01-24)

| HS Chapter | Deskripsi | Contoh Produk |
|------------|-----------|---------------|
| 01 | Live animals | Sapi, kambing, unggas |
| 02 | Meat and edible meat offal | Daging sapi, ayam, babi |
| 03 | Fish and crustaceans | Ikan, udang, kepiting |
| 04 | Dairy products, eggs, honey | Susu, keju, telur, madu |
| 05 | Products of animal origin | Kulit, bulu, tulang |
| 06 | Live trees and plants | Tanaman hias |
| 07 | Edible vegetables | Kentang, tomat, sayuran |
| 08 | Edible fruit and nuts | Apel, pisang, jeruk |
| 09 | Coffee, tea, spices | Kopi, teh, lada |
| 10 | Cereals | Beras, gandum, jagung |
| 11 | Milling products | Tepung, pati |
| 12 | Oil seeds and oleaginous fruits | Kedelai, kelapa sawit |
| 13 | Lac, gums, resins | Getah, resin |
| 14 | Vegetable plaiting materials | Rotan, bambu |
| 15 | Animal/vegetable fats and oils | Minyak goreng, margarin |
| 16 | Preparations of meat, fish | Sosis, kornet, sarden |
| 17 | Sugars and sugar confectionery | Gula, permen |
| 18 | Cocoa and cocoa preparations | Cokelat |
| 19 | Preparations of cereals | Roti, biskuit, pasta |
| 20 | Preparations of vegetables/fruits | Jus, selai, manisan |
| 21 | Miscellaneous edible preparations | Saus, bumbu, es krim |
| 22 | Beverages, spirits, vinegar | Minuman, wine, bir |
| 23 | Residues from food industries | Pakan ternak |
| 24 | Tobacco | Tembakau, rokok |

**Eksportir:** 🌍 **Negara-negara Mitra Trading Partners**

---

## 📏 Klasifikasi NTM (MAST)

### **SPS Measures (Sanitary and Phytosanitary) - Chapter A**

Regulasi untuk melindungi kesehatan manusia, hewan, dan tanaman.

| Grup | Kode | Deskripsi |
|------|------|-----------|
| **A1** | A13-A19 | Prohibition/restriction for SPS reasons |
| **A2** | A21-A29 | Tolerance limits for residues/contaminants |
| **A3** | A31-A39 | Labelling, marking, packaging requirements |
| **A4** | A41-A49 | Hygienic requirements |
| **A5** | A51-A59 | Treatment for elimination of plant/animal pests |
| **A6** | A61-A69 | Regulations on production processes |
| **A8** | A81-A89 | Conformity assessment (certification, testing, inspection) |
| **A9** | A9 | SPS measures not elsewhere specified (n.e.s.) |

**Contoh Konkrit:**
- **A31**: Labelling requirements (label nutrisi, halal, tanggal expired)
- **A41**: Hygiene practices during transport and storage
- **A82**: Testing requirement (uji laboratorium untuk pestisida)
- **A853**: Certification requirement (sertifikat veteriner, fitosanitari)

---

### **TBT Measures (Technical Barriers to Trade) - Chapter B**

Regulasi teknis untuk standar produk, kualitas, dan keamanan.

| Grup | Kode | Deskripsi |
|------|------|-----------|
| **B1** | B14-B19 | Authorization requirement for TBT reasons |
| **B2** | B21-B29 | Tolerance limits for residues/contaminants |
| **B3** | B31-B39 | Labelling, marking, packaging requirements |
| **B4** | B41-B49 | Production or post-production requirements |
| **B6** | B6 | Product identity requirement |
| **B7** | B7 | Product quality or performance requirement |
| **B8** | B81-B89 | Conformity assessment (certification, testing, inspection) |
| **B9** | B9 | TBT measures not elsewhere specified (n.e.s.) |

**Contoh Konkrit:**
- **B31**: Labelling (label merek, asal negara, komposisi bahan)
- **B7**: Quality standard (standar kualitas buah, daging)
- **B82**: Testing requirement (uji kualitas, kandungan gizi)
- **B853**: Certification of conformity (SNI, BPOM)

---

## 🔄 Data Flow untuk Kalkulasi ACRI

### **Step 1: Data Preparation**

```python
# Filter untuk Indonesia sebagai importir
indonesia_imports = data[data['Reporter'] == 'IDN']

# Filter untuk produk pangan (HS 01-24)
food_products = indonesia_imports[
    indonesia_imports['HSCode'].str[:2].astype(int).between(1, 24)
]

# Filter tahun yang relevan
data_clean = food_products[food_products['Year'] >= 2010]
```

### **Step 2: Identify Trading Partners**

```python
# Eksportir = negara-negara mitra (Partner)
exporters = data_clean['Partner'].unique()
exporters = [p for p in exporters if p != 'World']
```

### **Step 3: Get Exporter Regulations**

```python
# Ambil data regulasi domestik eksportir
exporter_regulations = data[
    (data['Reporter'].isin(exporters)) & 
    (data['HSCode'].str[:2].astype(int).between(1, 24))
]
```

### **Step 4: Combine Data**

```python
# Gabungkan data Indonesia (importir) dan eksportir
combined_data = pd.concat([
    indonesia_imports,
    exporter_regulations
], ignore_index=True)

# Remove duplicates
combined_data = combined_data.drop_duplicates()
```

---

## 📈 Karakteristik Data

### **Dimensi Data**

**Periode Waktu:**
- **Earliest:** 2010
- **Latest:** 2024
- **Update Frequency:** Varies by country (typically biennial atau tahunan)

**Geographic Coverage:**
- **Reporters:** 100+ negara
- **Partners:** Specific countries + "World" (untuk measures yang berlaku universal)

**Product Coverage:**
- **Total HS6 codes:** ~5,000 produk
- **Food products (HS 01-24):** ~1,200 produk

**NTM Coverage:**
- **SPS measures (Chapter A):** Agricultural & food products
- **TBT measures (Chapter B):** All products including food

---

## ⚠️ Data Quality Considerations

### **1. Missing Data**

**Issue:** Beberapa negara tidak melaporkan NTM secara lengkap

**Impact pada ACRI:**
- Jika eksportir tidak punya data → D_ipt = 0 → ACRI = 1 (worst case)
- Jika importir tidak punya data → F_ijpt = 0 → ACRI = 0 (best case)

**Handling:**
```python
# Fill missing NTM counts dengan 0
data['ntm_FullCov_nonH'] = data['ntm_FullCov_nonH'].fillna(0)
```

---

### **2. Temporal Coverage**

**Issue:** Data tidak tersedia untuk semua tahun

**Latest Year Flag:**
- Kolom `latest_year_flag` menandai data paling terbaru untuk country-product pair
- Value: 1 = latest year, 0 = historical data

**Handling:**
```python
# Gunakan data tahun terbaru
latest_data = data[data['latest_year_flag'] == 1]

# Atau spesifik tahun
year_data = data[data['Year'] == 2018]
```

---

### **3. Partner = "World"**

**Issue:** NTM dengan Partner = "World" berlaku untuk semua negara

**Impact pada ACRI:**
- Include di F_ijpt untuk SEMUA eksportir
- Represents universal import requirements

**Handling:**
```python
# Saat create F_ijpt, include both World and specific partner
F_ijpt = data[
    (data['Reporter'] == importer) &
    ((data['Partner'] == exporter) | (data['Partner'] == 'World'))
]
```

---

### **4. HS Nomenclature Changes**

**Issue:** HS codes berubah setiap 5 tahun (HS 2007, 2012, 2017, 2022)

**HSNomenclature values:**
- **H0:** HS 1988/1992
- **H1:** HS 1996
- **H2:** HS 2002
- **H3:** HS 2007
- **H4:** HS 2012/2017
- **H5:** HS 2022

**Handling:**
- Filter data dengan H4 atau H5 untuk konsistensi
- Atau gunakan correspondence table jika perlu

```python
# Filter HS version yang konsisten
data_h4 = data[data['HSNomenclature'] == 'H4']
```

---

## 💾 Data Storage & Format

### **File Formats**

| Format | Location | Size | Use Case |
|--------|----------|------|----------|
| **Stata (.dta)** | D:\LULUS UI\dataset\regulasi dan Ntms\TRAINS ntms\ | Large | Original UNCTAD format |
| **Parquet (.parquet)** | data_files\trainsNtms\ | Compressed | Fast processing with Polars/Pandas |
| **CSV (.csv)** | data_files\ | Readable | Export results |

### **Recommended Format untuk ACRI**

**Parquet** - Alasan:
- ✅ Kompresi tinggi (10x lebih kecil dari CSV)
- ✅ Read/write cepat
- ✅ Preserve data types
- ✅ Compatible dengan Pandas, Polars, PySpark

```python
# Load data
import pandas as pd
data = pd.read_parquet('ntms_indonesia.parquet')

# Atau dengan Polars (lebih cepat)
import polars as pl
data = pl.read_parquet('ntms_indonesia.parquet')
```

---

## 🔍 Data Validation Checklist

Sebelum kalkulasi ACRI, pastikan:

- [ ] Data memiliki kolom required: `Reporter`, `Partner`, `HSCode`, `NTMCode`, `Year`, `ntm_FullCov_nonH`
- [ ] HSCode 6-digit (standardized dengan leading zeros)
- [ ] Year dalam range yang diinginkan (2010-2024)
- [ ] No duplicate records (unique on: Reporter-Partner-HSCode-NTMCode-Year)
- [ ] NTM counts >= 0 (no negative values)
- [ ] NTMCode valid (format A/B + 1-4 digit)
- [ ] Reporter dan Partner menggunakan ISO3 code yang konsisten
- [ ] Missing values di-handle (fill dengan 0 atau drop)

---

## 📊 Sample Data Preview

### **Indonesia as Importer**

```
Year | Reporter | Partner | HSCode | NTMCode | ntm_FullCov_nonH
-----|----------|---------|--------|---------|------------------
2018 | IDN      | THA     | 010121 | A31     | 1
2018 | IDN      | THA     | 010121 | A853    | 1
2018 | IDN      | World   | 010121 | B82     | 1
2018 | IDN      | VNM     | 020130 | A41     | 1
```

**Interpretasi:**
- Indonesia (IDN) menerapkan NTM A31 (labelling) pada produk 010121 dari Thailand
- Indonesia juga menerapkan B82 (testing) pada 010121 dari semua negara (World)

---

### **Thailand as Exporter (Domestic Regulations)**

```
Year | Reporter | Partner | HSCode | NTMCode | ntm_FullCov_nonH
-----|----------|---------|--------|---------|------------------
2018 | THA      | World   | 010121 | A31     | 1
2018 | THA      | World   | 010121 | B7      | 1
```

**Interpretasi:**
- Thailand (THA) menerapkan NTM A31 dan B7 pada produk 010121-nya sendiri
- Ini akan menjadi vektor D_ipt untuk Thailand sebagai eksportir

---

## 🎯 Expected Output for ACRI

Setelah kalkulasi, data akan memiliki struktur:

```
exporter | importer | product | year | ntm_type | acri  | cos_theta | D_norm | F_norm | T_norm
---------|----------|---------|------|----------|-------|-----------|--------|--------|--------
THA      | IDN      | 010121  | 2018 | SPS      | 0.45  | 0.55      | 2.24   | 3.16   | 5.10
THA      | IDN      | 010121  | 2018 | TBT      | 0.32  | 0.68      | 1.41   | 1.73   | 2.83
VNM      | IDN      | 020130  | 2018 | SPS      | 0.78  | 0.22      | 1.00   | 4.00   | 5.00
```

---

## 📚 Data Sources & References

### **Primary Source**

**UNCTAD TRAINS Database**
- **Website:** https://trains.unctad.org/
- **Access:** Free (registration required)
- **Documentation:** https://unctad.org/topic/trade-analysis/non-tariff-measures

### **MAST Classification**

**Multi-Agency Support Team (MAST)**
- **Classification Guide:** http://unctad.org/en/PublicationsLibrary/ditctab20122_en.pdf
- **Description:** International standardized classification of NTMs

### **HS Classification**

**World Customs Organization (WCO)**
- **Website:** https://www.wcoomd.org/
- **HS 2022:** Latest version of Harmonized System

### **ISO Country Codes**

**ISO 3166-1 alpha-3**
- **Reference:** https://www.iso.org/iso-3166-country-codes.html
- **Indonesian Code:** IDN (360)

---

## 🔧 Technical Specifications

### **System Requirements**

**Minimum:**
- Python 3.8+
- RAM: 8 GB
- Storage: 5 GB untuk raw data

**Recommended:**
- Python 3.10+
- RAM: 16 GB
- Storage: 10 GB (termasuk processed data)
- SSD untuk fast I/O

### **Dependencies**

```txt
pandas>=1.5.0
polars>=0.19.0  # Optional, untuk performance
numpy>=1.23.0
pyarrow>=10.0.0  # Untuk parquet
```

---

## 📝 Notes

### **Data Update Schedule**

UNCTAD TRAINS biasanya update:
- **Frequency:** Biennial (every 2 years)
- **Lag time:** 1-2 years setelah collection
- **Example:** Data 2022 available pada 2024

### **Coverage by Country**

Tidak semua negara melaporkan NTM secara lengkap:
- **High coverage:** EU, USA, Japan, Korea, Indonesia
- **Medium coverage:** ASEAN countries, China, India
- **Low coverage:** African countries, small developing countries

### **Food Safety Focus**

Untuk produk pangan, SPS measures lebih relevan daripada TBT:
- **SPS:** Health, safety, pest control
- **TBT:** Quality, standards, technical specs

**Recommendation:** Hitung ACRI terpisah untuk SPS dan TBT, lalu analisis masing-masing.

---

## ✅ Quality Assurance

### **Data Validation Steps**

1. **Completeness Check:**
   ```python
   data.info()
   data.isnull().sum()
   ```

2. **Consistency Check:**
   ```python
   # Check valid ISO3 codes
   valid_countries = ['IDN', 'THA', 'SGP', ...]
   assert data['Reporter'].isin(valid_countries + ['World']).all()
   
   # Check valid HS codes (6 digits)
   assert data['HSCode'].str.len().eq(6).all()
   
   # Check valid NTM codes
   assert data['NTMCode'].str.match(r'^[AB]\d{1,4}$').all()
   ```

3. **Range Check:**
   ```python
   # Year range
   assert data['Year'].between(2010, 2024).all()
   
   # NTM counts non-negative
   assert (data['ntm_FullCov_nonH'] >= 0).all()
   ```

---

## 📞 Support & Contact

**Data Issues:**
- UNCTAD TRAINS Help: trains@unctad.org
- Technical documentation: https://trainsonline.unctad.org/

**Project Contact:**
- Researcher: [Your Name]
- Email: [Your Email]
- Institution: [Your Institution]

---

**Last Updated:** February 11, 2026  
**Version:** 1.0  
**Data Source:** UNCTAD TRAINS (2010-2024)  
**Analysis Focus:** Indonesia Food Imports ACRI Calculation
