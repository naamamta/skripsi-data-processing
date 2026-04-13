# ACRI Implementation - Installation & Testing Guide

## 📦 Installation

### Step 1: Check Python Version

```bash
python --version
# Should be Python 3.8+
```

### Step 2: Install Dependencies

```bash
# Navigate to ACRI directory
cd "D:\LULUS UI\codes\estimasi kualitas\04_calculations\ACRI"

# Install requirements
pip install -r requirements.txt
```

**Or install manually:**

```bash
pip install pandas numpy matplotlib seaborn pyarrow
```

### Step 3: Verify Installation

```python
# Run in Python
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

print("✓ All dependencies installed successfully!")
```

---

## 🧪 Testing

### Test 1: Basic Import

```python
from acri_implementation import ACRIProcessor

print("✓ Module imported successfully!")
```

### Test 2: Load Data

```python
from acri_implementation import ACRIProcessor

# Update with your data path
DATA_PATH = r"D:\LULUS UI\dataset\regulasi dan Ntms\TRAINS ntms\import_sliced_indo.dta"

try:
    processor = ACRIProcessor(DATA_PATH, 'ntm_FullCov_nonH')
    print("✓ Data loaded successfully!")
    processor.print_data_summary()
except Exception as e:
    print(f"✗ Error: {e}")
```

### Test 3: Single Calculation

```python
from acri_implementation import ACRIProcessor

DATA_PATH = r"D:\LULUS UI\dataset\regulasi dan Ntms\TRAINS ntms\import_sliced_indo.dta"

processor = ACRIProcessor(DATA_PATH, 'ntm_FullCov_nonH')

# Get first available combination
first_row = processor.data.iloc[0]
reporter = first_row['Reporter']
partners = processor.data[
    (processor.data['Reporter'] == reporter) & 
    (processor.data['Partner'] != 'World')
]['Partner'].unique()

if len(partners) > 0:
    result = processor.calculate_acri(
        exporter=partners[0],
        importer=reporter,
        product=first_row['HSCode'],
        year=first_row['Year'],
        ntm_type='SPS'
    )
    
    print("✓ Single calculation successful!")
    print(f"  ACRI: {result['acri']:.4f}")
    print(f"  Exporter: {result['exporter']}")
    print(f"  Importer: {result['importer']}")
    print(f"  Product: {result['product']}")
else:
    print("No valid exporter found for testing")
```

### Test 4: Small Batch

```python
from acri_implementation import ACRIProcessor
import pandas as pd

DATA_PATH = r"D:\LULUS UI\dataset\regulasi dan Ntms\TRAINS ntms\import_sliced_indo.dta"

processor = ACRIProcessor(DATA_PATH, 'ntm_FullCov_nonH')

# Get summary
summary = processor.get_data_summary()

# Create small test batch (3 exporters, 5 products, 1 year)
exporters = [p for p in summary['partners'] if p not in ['World', 'WLD']][:3]
products = list(processor.data['HSCode'].unique())[:5]
years = [summary['years'][-1]]

# Generate combinations
combinations = pd.DataFrame({
    'exporter': exporters * len(products),
    'importer': summary['reporters'][0],
    'product': products * len(exporters),
    'year': years * len(exporters) * len(products)
})

print(f"Test batch: {len(combinations)} combinations")

# Calculate
results = processor.calculate_acri_batch(
    combinations=combinations,
    ntm_type='SPS',
    verbose=True
)

print(f"\n✓ Batch calculation successful!")
print(f"  Results: {len(results)} rows")
print(f"  Mean ACRI: {results['acri'].mean():.4f}")
```

### Test 5: Full Pipeline (Small)

```python
from acri_implementation import ACRIProcessor

DATA_PATH = r"D:\LULUS UI\dataset\regulasi dan Ntms\TRAINS ntms\import_sliced_indo.dta"

processor = ACRIProcessor(DATA_PATH, 'ntm_FullCov_nonH')

# Get summary
summary = processor.get_data_summary()

# Small test: 2 exporters, 3 products, 1 year
exporters = [p for p in summary['partners'] if p not in ['World', 'WLD']][:2]
products = list(processor.data['HSCode'].unique())[:3]
years = [summary['years'][-1]]

print(f"Test configuration:")
print(f"  Exporters: {exporters}")
print(f"  Products: {products}")
print(f"  Years: {years}")

# Run full pipeline
results = processor.calculate_acri_full(
    importer=summary['reporters'][0],
    exporters=exporters,
    products=products,
    years=years,
    ntm_types=['SPS'],
    output_path='test_results'
)

print("\n✓ Full pipeline test successful!")
print(f"  Check 'test_results' folder for output")
```

---

## 🔍 Troubleshooting

### Issue: Module not found

```bash
# Make sure you're in the right directory
cd "D:\LULUS UI\codes\estimasi kualitas\04_calculations\ACRI"

# Try running from this directory
python quick_start.py
```

### Issue: DLL load failed (Windows)

**Solution:** Install Visual C++ Redistributable
- Download from: https://aka.ms/vs/17/release/vc_redist.x64.exe

### Issue: Memory error with large data

**Solution 1:** Use Parquet format (faster & smaller)

```python
# Convert once
import pandas as pd
df = pd.read_stata('data.dta')
df.to_parquet('data.parquet')

# Use Parquet
processor = ACRIProcessor('data.parquet')
```

**Solution 2:** Process in smaller batches

```python
# Filter to specific year
results = processor.calculate_acri_full(years=[2024])
```

### Issue: Calculation very slow

**Tips:**
1. Use SSD for data storage
2. Convert to Parquet format
3. Reduce number of combinations (filter by year/products)
4. Close other applications to free up memory

---

## ✅ Validation Checklist

Run through this checklist before full calculation:

### Data Validation
- [ ] Data file exists and accessible
- [ ] Required columns present: Year, Reporter, Partner, HSCode, NTMCode, ntm_FullCov_nonH
- [ ] No missing values in key columns
- [ ] HSCode is 6 digits
- [ ] Year range is correct (e.g., 2010-2024)
- [ ] Countries use ISO3 codes (e.g., IDN, THA)

### Environment Validation
- [ ] Python 3.8+ installed
- [ ] All dependencies installed
- [ ] Sufficient disk space (at least 2x data size)
- [ ] Sufficient memory (at least 2x data size)

### Code Validation
- [ ] Can import acri_implementation module
- [ ] Can load data successfully
- [ ] Can calculate single ACRI
- [ ] Can run small batch (10 combinations)
- [ ] Output directory writable

### Results Validation
- [ ] Results CSV created
- [ ] ACRI values in [0, 1] range
- [ ] Distribution looks reasonable (not all 0 or 1)
- [ ] Sample size matches expectations
- [ ] No errors in console

---

## 🚀 Quick Start Commands

After installation, run one of these:

### Option 1: Quick Start (Easiest)

```bash
python quick_start.py
```

Edit configuration in `quick_start.py` first!

### Option 2: Examples

```bash
python acri_examples.py
```

Uncomment the example you want to run.

### Option 3: Custom Script

```python
from acri_implementation import ACRIProcessor

# Your custom code here
processor = ACRIProcessor('data.dta', 'ntm_FullCov_nonH')
results = processor.calculate_acri_full(output_path='results')
```

---

## 📊 Performance Tips

### For Fast Calculation:
1. ✅ Use Parquet format
2. ✅ Filter to specific years
3. ✅ Use SSD storage
4. ✅ Close other programs
5. ✅ Process in batches if needed

### For Large Datasets:
1. ✅ Increase virtual memory/page file
2. ✅ Process by year
3. ✅ Process by product category
4. ✅ Use 64-bit Python
5. ✅ Consider using Polars (faster than Pandas)

---

## 📞 Getting Help

If you encounter issues:

1. **Check this guide** first
2. **Review README.md** for usage examples
3. **Check data format** in data_desc.md
4. **Review method** in acri_method.md
5. **Test with small sample** first

---

## 🎓 Learning Resources

### Recommended Order:

1. **Read:** acri_method.md (understand the method)
2. **Read:** data_desc.md (understand the data)
3. **Read:** README.md (usage guide)
4. **Run:** Test scripts above (validate installation)
5. **Run:** quick_start.py (first real calculation)
6. **Run:** acri_examples.py (explore different scenarios)
7. **Run:** acri_analysis.py (analyze results)

### Time Estimate:

- Reading documentation: 30-45 minutes
- Installation & testing: 10-15 minutes
- First calculation: 5-60 minutes (depends on data size)
- Analysis: 15-30 minutes

**Total:** 1-3 hours to fully understand and run

---

## ✨ Success Indicators

You'll know everything is working when:

✅ No errors during import  
✅ Data loads successfully  
✅ Can calculate single ACRI  
✅ Batch calculation completes  
✅ Results CSV files created  
✅ ACRI values look reasonable (mean 0.3-0.7)  
✅ Can analyze and plot results  

---

**Installation Complete!** 🎉

Now run: `python quick_start.py`

---

**Version:** 1.0  
**Last Updated:** February 11, 2026  
**Status:** Production Ready
