from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from more_itertools import divide
import pandas as pd
import time
import psycopg2
from psycopg2.extras import execute_values
import os
import random
from itertools import accumulate
import re
from sqlalchemy import create_engine
from datetime import datetime
import sys


#inisialisasi kode hs
hs_master = pd.read_excel("HSCode_Master.xlsx", dtype={'HS Code':str})
hs_master['HS Code'] = hs_master['HS Code'].apply('{:0>8}'.format) # pertahankan angka nol di awal kodenya

# rename juga kolomnya untuk memudahkan
hs_master.rename(columns={'Description (2022-now)': 'Description'}, inplace=True)
hs_master.rename(columns={'HS Code': 'HS_10'}, inplace=True)


# karena ada lebih dari 1700 produk, maka perlu dipecah menjadi beberapa batch
# setiap batch maksimal 20 produk, dengan jumlah batch 87
hs_10_list = hs_master['HS_10'].tolist()
#hs_batches = [list(batch) for batch in divide(87, hs_10_list)] # di websitenya bps, maksimal bisa input 20 produk dalam sekali pencarian
hs_batches = [list(batch) for batch in divide(87, hs_10_list)] # untuk testing, kita bagi menjadi batch 2 produk dulu

years = list(range(2014, 2025)) # dari tahun 2014 sampai 2023
# buat sublist dengan list comprehension yang kemudian dikonversi menjadi string
years_str = [str(year) for year in years]

# bagi menjadi dua sublist
sublist_1 = years_str[:4] 
sublist_2 = years_str[4:8] 
sublist_3 = years_str[8:] 
years = [sublist_1, sublist_2, sublist_3] # gabungkan menjadi list of list. Jadinya akan menjadi nested list => semacam array kalau di javascript

url = 'https://www.bps.go.id/id/exim'

def read_last_completed_batch():
    if os.path.exists("last_completed_batch.txt"):
        with open("last_completed_batch.txt", "r") as file:
            return int(file.read().strip())
    return 0

#next, we need to create a function to save the last completed batch index
def save_last_completed_batch(index):
    with open("last_completed_batch.txt","w") as file:
        file.write(str(index))

def read_last_sublist_index():
    if os.path.exists("last_sublist_index.txt"):
        with open("last_sublist_index.txt", "r") as file:
            return int(file.read().strip())
    return 0

def save_last_sublist_index(index):
    with open("last_sublist_index.txt","w") as file:
        file.write(str(index))

def wait_and_click(page, selector, max_wait=30):
    """Simple wait and click function"""
    try:
        element = page.wait_for_selector(selector, timeout=max_wait*1000)
        element.click()
        return True
    except:
        return False

def wait_and_type(page, selector, text, max_wait=30):
    """Simple wait and type function"""
    try:
        element = page.wait_for_selector(selector, timeout=max_wait*1000)
        element.click()
        element.fill("")
        element.type(text, delay=random.uniform(50, 150))
        return True
    except:
        return False

def check_if_no_export_data(page):
    """
    Check if the page shows 'Data Ekspor tidak tersedia' (No export data available)
    This happens when there's no export data for the selected HS codes.
    
    Returns:
        bool: True if no data available, False if data exists
    """
    try:
        # Check for the presence of "Data Ekspor tidak tersedia" message
        no_data_indicators = [
            'Data Ekspor tidak tersedia',
            'Data Impor tidak tersedia',
            'tidak tersedia'
        ]
        
        # Get page content
        content = page.content()
        
        # Check if any "no data" indicator is present
        for indicator in no_data_indicators:
            if indicator in content:
                print(f"[EMPTY_STATE] Found indicator: '{indicator}'")
                return True
        
        # Double-check: Try to find pvtTable element
        try:
            pvt_table = page.locator('.pvtTable').first
            if pvt_table.is_visible(timeout=2000):
                print("[DATA_FOUND] Pivot table detected, data is available")
                return False
        except:
            # If pvtTable not found within timeout, likely no data
            print("[EMPTY_STATE] No .pvtTable found - confirming no data state")
            return True
        
        return False
        
    except Exception as e:
        print(f"[CHECK_DATA ERROR] Error checking data availability: {e}")
        # Default to False to attempt processing (fail-safe)
        return False

def process_batch(page, batch, current_years):
    """Process a single batch of HS codes"""
    print(f"[BATCH] Processing {len(batch)} HS codes")
    
    # Simple retry logic
    for attempt in range(3):
        try:
            # Navigate to page if not already there
            if not page.url.endswith('/exim'):
                print("[NAV] Navigating to main page...")
                page.goto(url, wait_until="domcontentloaded")
                
                # Enhanced waiting for page load
                wait_for_react_app_load(page)
                wait_for_cloudflare_clearance(page)
                time.sleep(random.uniform(1, 2))  # Reduced from 3-5 to 1-2
            
            # Wait for React app to be ready
            print("[REACT] Waiting for React app to load...")
            app_loaded = wait_for_react_app_load(page, max_wait_seconds=15)
            if not app_loaded:
                take_debug_screenshot(page, "ERROR_react_load_failed")
                raise Exception("React app failed to load properly")
            
            # Find the main container
            print("[ELEMENT] Looking for main container...")
            container = page.locator('.w-full').first
            container.wait_for(state="visible", timeout=45000)
            
            # Select data type - Import option for 2nd radio button, and 1st for Export
            print("[FORM] Selecting Export data type...")
            if not robust_element_interaction(page, '#jenis-radio-1', 'click'):
                raise Exception("Failed to select Export radio button")
            time.sleep(random.uniform(1, 2))
            
            # Select aggregation type
            print("[FORM] Selecting aggregation type...")
            agregasi_selector = '#react-select-filter-agregasi-input'
            if not robust_element_interaction(page, agregasi_selector, 'fill', 'Menurut Kode HS'):
                raise Exception("Failed to select aggregation type")
            
            page.keyboard.press("Enter")
            time.sleep(random.uniform(1, 2))
            
            # Select HS type
            print("[FORM] Selecting HS type...")
            jenishs_selector = '#react-select-filter-jenishs-input'
            if not robust_element_interaction(page, jenishs_selector, 'fill', 'HS Full'):
                raise Exception("Failed to select HS type")
            
            page.keyboard.press("Enter")
            time.sleep(random.uniform(1, 2))
            
            # Input years
            print(f"[FORM] Selecting years: {current_years}")
            year_selector = '#react-select-5-input'
            
            # Click on the year selector to open the dropdown
            if not robust_element_interaction(page, year_selector, 'click'):
                raise Exception("Failed to click year selector")
            
            time.sleep(0.5)
            
            # Input each year without clearing previous selections
            for idx, yrs in enumerate(current_years):
                # Type the year directly without filling the field
                page.keyboard.type(yrs)
                time.sleep(0.3)
                page.keyboard.press("Enter")
                time.sleep(0.3)
                
                # Don't press Escape as it closes the dropdown
                # Only wait briefly before next input
                if idx < len(current_years) - 1:
                    time.sleep(0.5)
            page.keyboard.press("Escape")
            
            # Input HS codes with dynamic selector detection
            print(f"[FORM] Selecting HS codes: {batch}")
            input_field_hs = None
            
            # Try to find the HS input field dynamically
            for i in range(10, 20):  # Expanded range
                try:
                    selector = f'#react-select-{i}-input'
                    temp_input = page.locator(selector)
                    if temp_input.is_visible(timeout=1000):
                        input_field_hs = temp_input
                        print(f"[FORM] Found HS input field: {selector}")
                        break
                except:
                    continue
            
            if not input_field_hs:
                # Alternative selector approach
                try:
                    input_field_hs = page.locator('input[placeholder*="HS"]').first
                    if not input_field_hs.is_visible():
                        input_field_hs = page.locator('input[id*="react-select"]:not([id*="filter"])').last
                except:
                    take_debug_screenshot(page, "ERROR_no_hs_input_found")
                    raise Exception("Could not find HS code input field")
            
            # Input each HS code
            for idx, hsc in enumerate(batch):
                print(f"[FORM] Entering HS code {idx+1}/{len(batch)}: {hsc}")
                
                try:
                    input_field_hs.click()
                    time.sleep(0.3)
                    input_field_hs.fill(hsc)
                    time.sleep(0.5)  # Reduced from 2-4 to 0.5
                    page.keyboard.press("ArrowDown")
                    page.keyboard.press("Enter")
                    time.sleep(0.3)  # Reduced from 0.5-1 to 0.3
                        
                except Exception as hs_error:
                    print(f"[ERROR] Failed to input HS code {hsc}: {hs_error}")
                    take_debug_screenshot(page, f"ERROR_hs_code_{idx}")
                    raise
            page.keyboard.press("Escape")
            
            # IMPORTANT: Scroll down to make create button visible after HS input
            print("[FORM] Scrolling to create button area...")
            # Use a more controlled scroll to avoid going too far
            page.evaluate("window.scrollBy(0, 300)")
            time.sleep(0.5)
            
            # Create table with enhanced waiting
            print("[TABLE] Creating table...")
            create_button_selector = '//*[@id="ss"]/div[2]/div[9]/button' #//*[@id="ss"]/div[2]/div[9]/button
            if not robust_element_interaction(page, create_button_selector, 'click'):
                # Try alternative selectors
                alt_selectors = [
                    'button:has-text("Buat Tabel")',
                    'button[type="submit"]',
                    'button:has-text("Create")'
                ]
                
                button_clicked = False
                for alt_sel in alt_selectors:
                    try:
                        page.locator(alt_sel).click(timeout=5000)
                        button_clicked = True
                        break
                    except:
                        continue
                
                if not button_clicked:
                    take_debug_screenshot(page, "ERROR_create_button_not_found")
                    raise Exception("Failed to click create table button")
            
            # Enhanced waiting for table generation
            print("[TABLE] Waiting for table to generate...")
            try:
                # Wait for network activity to settle
                page.wait_for_load_state('networkidle', timeout=30000)
            except:
                print("[TABLE] Network didn't settle, continuing...")
            
            # Wait additional time for table rendering
            time.sleep(random.uniform(5, 8))
            
            # ===== CHECK FOR EMPTY STATE (NO DATA) =====
            print("[CHECK] Verifying if export data is available...")
            if check_if_no_export_data(page):
                print(f"[SKIP] ⚠️  No export data available for batch: {batch}")
                print(f"[SKIP] This is normal - some HS codes may have no export activity")
                print(f"[SKIP] Skipping to next batch...")
                take_debug_screenshot(page, "SKIP_no_export_data")
                
                # Return special status to indicate skip
                return {
                    "status": "SKIP",
                    "reason": "No export data available",
                    "hs_codes": batch
                }
            
            print("[TABLE] ✓ Export data confirmed, proceeding with table extraction...")
            
            # Wait for table container with multiple selector attempts
            table_container = None
            table_selectors = [
                'xpath=//*[@id="ss"]/div[3]/div/div[2]',
                '#ss div:nth-child(3) div div:nth-child(2)',
                '.pvtTable',
                'table',
                '[class*="table"]'
            ]
            
            for selector in table_selectors:
                try:
                    container = page.locator(selector).first
                    container.wait_for(state="visible", timeout=20000)
                    table_container = container
                    print(f"[TABLE] Found table with selector: {selector}")
                    break
                except:
                    continue
            
            if not table_container:
                take_debug_screenshot(page, "ERROR_table_not_found")
                raise Exception("Table container not found after creation")
            
            # Capture value table
            table_html = table_container.inner_html()
            table_text = table_container.inner_text()
            print("[TABLE] Captured value table (Nilai US$)")
            
            # Switch to quantity data
            print("[QUANTITY] Switching to Berat (KG)")
            
            # Find and click the dropdown with better error handling
            dropdown_selectors = [
                'button[role="combobox"]:has-text("Nilai (US $)")',
                'button:has-text("Nilai (US $)")',
                '[role="combobox"]',
                'select'
            ]
            
            dropdown_clicked = False
            for dropdown_sel in dropdown_selectors:
                try:
                    page.locator(dropdown_sel).first.click(timeout=5000)
                    dropdown_clicked = True
                    print(f"[DROPDOWN] Clicked dropdown: {dropdown_sel}")
                    break
                except:
                    continue
            
            if not dropdown_clicked:
                take_debug_screenshot(page, "ERROR_dropdown_not_found")
                raise Exception("Failed to find value/quantity dropdown")
            
            time.sleep(random.uniform(1, 2))
            
            # Select quantity option
            try:
                page.wait_for_selector('[role="option"]', state="visible", timeout=10000)
                page.locator('[role="option"]').filter(has_text="Berat (KG)").first.click()
                print("[DROPDOWN] Selected Berat (KG) option")
            except:
                # Alternative approach
                try:
                    page.locator('text="Berat (KG)"').click()
                except:
                    take_debug_screenshot(page, "ERROR_quantity_option_not_found")
                    raise Exception("Failed to select Berat (KG) option")
            
            # Wait for table to refresh
            try:
                page.wait_for_load_state('networkidle', timeout=20000)
            except:
                pass
            time.sleep(random.uniform(3, 5))
            
            # Wait for table to update
            table_container.wait_for(state="visible", timeout=45000)
            
            # Capture quantity table
            table_html_quantity = table_container.inner_html()
            print("[QUANTITY] Captured quantity table (Berat KG)")
            
            return {
                "status": "SUCCESS",
                "table_html": table_html,
                "table_text": table_text,
                "table_html_quantity": table_html_quantity,
                "hs_codes": batch
            }
        
        except Exception as e:
            print(f"[ERROR] Attempt {attempt + 1} failed: {e}")
            
            # Take error screenshot
            take_debug_screenshot(page, f"ERROR_attempt_{attempt+1}")
            
            # Log page content for debugging
            try:
                content = page.content()
                error_log_file = f"debug_screenshots/error_content_attempt_{attempt+1}.html"
                with open(error_log_file, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"[DEBUG] Page content saved to: {error_log_file}")
            except:
                pass
            
            if attempt < 2:
                print(f"[RETRY] Retrying attempt {attempt + 2}...")
                time.sleep(random.uniform(5, 8))
                
                try:
                    # Force reload with cache clearing
                    page.reload(wait_until='domcontentloaded')
                    wait_for_react_app_load(page)
                    wait_for_cloudflare_clearance(page)
                    time.sleep(random.uniform(3, 5))
                    
                except Exception as reload_error:
                    print(f"[RELOAD ERROR] {reload_error}")
                    page.goto(url, wait_until="domcontentloaded")
                    wait_for_react_app_load(page)
                    wait_for_cloudflare_clearance(page)
                    time.sleep(random.uniform(3, 5))
                    
            else:
                raise Exception(f"Failed to process batch after 3 attempts. Last error: {e}")

def parse_pivot_table(table_html):
    """
    Parse pivot table HTML and extract structured data
    Returns: (kode_hs, tahun, body_data, cnt_col_spn_dict, month_labels)
    """
    soup = BeautifulSoup(table_html, 'html.parser')
    pvt_table = soup.find(class_='pvtTable')
    
    if not pvt_table:
        print("[PARSE ERROR] No pivot table found in HTML")
        print("[PARSE ERROR] This may indicate 'Data tidak tersedia' state")
        raise ValueError("Pivot table not found in HTML - likely no data available for this query")
    
    headers = pvt_table.find("thead")
    tbody = pvt_table.find("tbody")
    
    if not headers or not tbody:
        print("[PARSE ERROR] Invalid table structure - missing headers or tbody")
        raise ValueError("Invalid pivot table structure")
    
    # Extract header information
    headers_col = []
    header_rows = headers.find_all("tr")
    
    if len(header_rows) < 3:
        print(f"[PARSE ERROR] Expected at least 3 header rows, found {len(header_rows)}")
        raise ValueError("Invalid pivot table header structure")
    
    countries_header = header_rows[0]
    months = header_rows[2]

    # Create countries dict (country name and their colspan)
    cnt_col_spn_dict = {}
    for ctr in countries_header.find_all(class_="pvtColLabel"):
        colspan = int(ctr.get("colspan", 1))
        cnt_col_spn_dict[ctr.get_text(strip=True)] = colspan
    
    # Extract month headers
    for mont in months.find_all("th")[1:]:
        headers_col.append(mont.get_text(strip=True))
    headers_col.append("Total")

    # Parse tbody with rowspan handling
    tr_body_rows = tbody.find_all("tr")[:-1]  # Exclude total row
    kode_hs = []
    tahun = []
    body_data = []
    
    current_hs = None
    remaining_span = 0

    for tr in tr_body_rows:
        th_elements = tr.find_all("th")
        
        if len(th_elements) >= 2:
            # First row for an HS code (anchor)
            hs_cell = th_elements[0]
            year_cell = th_elements[1]
            
            current_hs = hs_cell.get_text(strip=True)
            remaining_span = int(hs_cell.get("rowspan") or 1)
            
            year_val = year_cell.get_text(strip=True)
            kode_hs.append(current_hs)
            tahun.append(year_val)
            remaining_span -= 1
        elif len(th_elements) == 1:
            # Continuation row (only year)
            year_val = th_elements[0].get_text(strip=True)
            if current_hs is None:
                continue
            kode_hs.append(current_hs)
            tahun.append(year_val)
            remaining_span -= 1
        
        if remaining_span == 0:
            current_hs = None
        
        # Extract numeric values (exclude total column)
        td_elements = tr.find_all("td")
        row_vals = []
        for td in td_elements[:-1]:
            txt = td.get_text(strip=True)
            if txt in ("", "-", "–", "—"):
                row_vals.append(0.0)
                continue
            txt = txt.replace(",", "")
            try:
                row_vals.append(float(txt))
            except ValueError:
                row_vals.append(0.0)
        if row_vals:
            body_data.append(row_vals)
    
    # Extract month labels
    month_labels = []
    for h in headers_col:
        if h == 'Total':
            continue
        if h.startswith('[') and h not in month_labels:
            month_labels.append(h)
        if len(month_labels) == 12:
            break
    
    return kode_hs, tahun, body_data, cnt_col_spn_dict, month_labels


def split_hs_code(full_hs):
    """
    Split HS code string like '[01012900] Live horses...' into code and description
    """
    m = re.match(r"\[(\d+)\]\s*(.*)", full_hs.strip())
    if m:
        return m.group(1), m.group(2).strip()
    else:
        return full_hs.strip(), ""


def build_long_from_parsed(kode_hs, tahun, body_data, cnt_col_spn_dict, month_labels):
    """
    Build long format DataFrame from parsed table data
    Returns: (df_long, df_wide)
    """
    spans = list(cnt_col_spn_dict.items())
    boundaries = [0] + list(accumulate(span for _, span in spans))
    
    records = []
    for hs_full, yr, row_vals in zip(kode_hs, tahun, body_data):
        hs_code, hs_desc = split_hs_code(hs_full)
        
        for idx, (country, span) in enumerate(spans):
            start = boundaries[idx]
            end = start + span
            segment = row_vals[start:end] if start < len(row_vals) else []
            if not segment:
                continue
            month_slice = segment[:len(month_labels)]
            for m_label, val in zip(month_labels, month_slice):
                records.append((hs_code, hs_desc, yr, country, m_label, val))
    
    df_long = pd.DataFrame(records, columns=['Kode_HS', 'Deskripsi_HS', 'Tahun', 'Country', 'Bulan', 'Value'])
    
    # Pivot to wide (optional)
    df_wide = (df_long
        .pivot_table(
            index=['Kode_HS', 'Deskripsi_HS', 'Tahun', 'Country'], 
            columns='Bulan', 
            values='Value', 
            aggfunc='sum'
        )
        .reset_index())
    
    ordered = ['Kode_HS', 'Deskripsi_HS', 'Tahun', 'Country'] + [m for m in month_labels if m in df_wide.columns]
    df_wide = df_wide[ordered]
    
    return df_long, df_wide


def prepare_df_long_for_db(df_long_input):
    """
    Prepare df_long for database insertion
    """
    df_prep = df_long_input.copy()

    month_mapping = {
        '[01] Januari': 1, '[02] Februari': 2, '[03] Maret': 3,
        '[04] April': 4, '[05] Mei': 5, '[06] Juni': 6,
        '[07] Juli': 7, '[08] Agustus': 8, '[09] September': 9,
        '[10] Oktober': 10, '[11] November': 11, '[12] Desember': 12
    }

    df_prep['Bulan_Num'] = df_prep['Bulan'].map(month_mapping)
    df_prep['Kode_HS'] = df_prep['Kode_HS'].astype(str)
    df_prep['Deskripsi_HS'] = df_prep['Deskripsi_HS'].astype(str)
    df_prep['Tahun'] = df_prep['Tahun'].astype(int)
    df_prep['Country'] = df_prep['Country'].astype(str)
    df_prep['Value'] = df_prep['Value'].astype(float)
    df_prep['Bulan_Num'] = df_prep['Bulan_Num'].astype(int)
    
    df_final = df_prep[['Kode_HS', 'Deskripsi_HS', 'Tahun', 'Country', 'Bulan_Num', 'Value']].copy()
    df_final.columns = ['kode_hs', 'deskripsi_hs', 'tahun', 'country', 'bulan', 'value']
    
    return df_final


def create_db_engine():
    """Create SQLAlchemy engine for database connection"""
    DB_CONFIG = {
        'host': 'ap-southeast-2.sql.xata.sh',
        'port': 5432,
        'database': 'data-naam',
        'user': 'fplm7j',
        'password': 'xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2'
    }
    connection_string = f"postgresql://{DB_CONFIG['user']}:{DB_CONFIG['password']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
    return create_engine(connection_string)


def upload_to_postgres_bulk(df_prepared, table_name, batch_size=5000, max_retries=3):
    """
    Upload DataFrame to PostgreSQL using bulk insert with retry logic
    Fixed version using direct psycopg2 connection instead of SQLAlchemy
    """
    DB_CONFIG = {
        'host': 'ap-southeast-2.sql.xata.sh',
        'port': 5432,
        'database': 'data-naam',
        'user': 'fplm7j',
        'password': 'xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2'
    }
    
    for attempt in range(max_retries):
        conn = None
        try:
            print(f"[DB] Attempt {attempt + 1}/{max_retries} to upload {len(df_prepared)} records to {table_name}")
            
            # Use direct psycopg2 connection instead of SQLAlchemy
            conn = psycopg2.connect(**DB_CONFIG)
            cur = conn.cursor()
            
            # Convert DataFrame to list of tuples
            values = [tuple(row) for row in df_prepared.itertuples(index=False)]
            
            # Use execute_values for efficient bulk insert with proper ON CONFLICT
            insert_query = f"""
                INSERT INTO "{table_name}" (kode_hs, deskripsi_hs, tahun, country, bulan, value)
                VALUES %s
                ON CONFLICT (kode_hs, tahun, country, bulan) DO UPDATE SET
                    deskripsi_hs = EXCLUDED.deskripsi_hs,
                    value = EXCLUDED.value,
                    created_at = CURRENT_TIMESTAMP
            """
            
            execute_values(cur, insert_query, values, template=None, page_size=batch_size)
            conn.commit()
            
            print(f"[DB] ✓ Successfully uploaded {len(df_prepared)} records to {table_name}")
            return True
            
        except Exception as e:
            print(f"[ERROR] Upload attempt {attempt + 1} failed: {e}")
            import traceback
            traceback.print_exc()
            
            if attempt < max_retries - 1:
                wait_time = (attempt + 1) * 5  # Progressive wait: 5s, 10s, 15s
                print(f"[DB] Retrying in {wait_time} seconds...")
                time.sleep(wait_time)
            else:
                print(f"[DB] ✗ Failed to upload to {table_name} after {max_retries} attempts")
                return False
        finally:
            if conn:
                conn.close()


def create_table_if_not_exists(table_name):
    """
    Create table with appropriate schema if it doesn't exist
    """
    DB_CONFIG = {
        'host': 'ap-southeast-2.sql.xata.sh',
        'port': 5432,
        'database': 'data-naam',
        'user': 'fplm7j',
        'password': 'xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2'
    }
    
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        
        create_table_sql = f"""
        CREATE TABLE IF NOT EXISTS "{table_name}" (
            id BIGSERIAL PRIMARY KEY,
            kode_hs VARCHAR(20) NOT NULL,
            deskripsi_hs TEXT,
            tahun INTEGER NOT NULL,
            country VARCHAR(100) NOT NULL,
            bulan INTEGER NOT NULL CHECK (bulan >= 1 AND bulan <= 12),
            value NUMERIC(15,2) DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(kode_hs, tahun, country, bulan)
        );
        
        CREATE INDEX IF NOT EXISTS "idx_{table_name}_tahun" ON "{table_name}"(tahun);
        CREATE INDEX IF NOT EXISTS "idx_{table_name}_country" ON "{table_name}"(country);
        CREATE INDEX IF NOT EXISTS "idx_{table_name}_kode_hs" ON "{table_name}"(kode_hs);
        """
        
        cur.execute(create_table_sql)
        conn.commit()
        return True
        
    except Exception as e:
        print(f"[ERROR] Table creation failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        if 'cur' in locals():
            cur.close()
        if 'conn' in locals():
            conn.close()


def dbprocess_and_upload_table(table_html, table_name, table_type="value"):
    """
    Parse table HTML and upload to database with retry logic
    Args:
        table_html: HTML string of the pivot table
        table_name: Name of database table (e.g., 'data_export_val_bps' or 'data_export_qty_bps')
        table_type: Type of table for logging ('value' or 'quantity')
    """
    try:
        print(f"[PARSE] Parsing {table_type} table")
        
        # Parse table
        kode_hs, tahun, body_data, cnt_col_spn_dict, month_labels = parse_pivot_table(table_html)
        
        # Build long format
        print(f"[TRANSFORM] Converting {table_type} to long format")
        df_long, df_wide = build_long_from_parsed(kode_hs, tahun, body_data, cnt_col_spn_dict, month_labels)
        print(f"[DATA] Generated {df_long.shape[0]} records for {table_type}")
        
        # Prepare for database
        df_db_ready = prepare_df_long_for_db(df_long)
        
        # Validate data
        print(f"[VALIDATE] Checking {table_type} data: {len(df_db_ready)} records")
        null_check = df_db_ready.isnull().sum()
        if null_check.any():
            print(f"[WARNING] Found null values in {table_type}: {null_check[null_check > 0].to_dict()}")
        
        # Create table if not exists
        table_created = create_table_if_not_exists(table_name)
        
        if table_created:
            # Upload to database with retry (handled in upload_to_postgres_bulk)
            success = upload_to_postgres_bulk(df_db_ready, table_name, batch_size=5000, max_retries=3)
            
            if success:
                print(f"[SUCCESS] Uploaded {len(df_db_ready)} {table_type} records to {table_name}")
                return True
            else:
                print(f"[ERROR] Upload failed for {table_type} after 3 retry attempts")
                return False
        else:
            print(f"[ERROR] Table creation failed for {table_name}")
            return False
            
    except Exception as e:
        print(f"[ERROR] Failed to process {table_type} table: {e}")
        import traceback
        traceback.print_exc()
        return False

def save_manual_browser_session():
    """Helper to save session from manual browser for first time"""
    with sync_playwright() as p:
        # Launch in GUI mode FIRST TIME ONLY
        browser = p.firefox.launch(
            headless=False,  # MUST be GUI
            firefox_user_prefs={
                'dom.webdriver.enabled': False,
                'useAutomationExtension': False,
            }
        )
        
        context = browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
            locale='id-ID',
            timezone_id='Asia/Jakarta',
        )
        
        page = context.new_page()
        
        print("[MANUAL] Opening BPS website in GUI mode...")
        print("[MANUAL] Please interact with the page manually (scroll, click, etc)")
        print("[MANUAL] Wait until Cloudflare challenge is passed and page loads completely")
        print("[MANUAL] Then press ENTER in this console...")
        
        page.goto(url)
        
        # Wait for user to manually pass Cloudflare
        input("\n>>> Press ENTER after you've successfully loaded the page in the browser... ")
        
        # Save the session
        context.storage_state(path="browser_state.json")
        print("[MANUAL] ✓ Session saved to browser_state.json")
        print("[MANUAL] You can now run the scraper with this saved session")
        
        browser.close()

# --- Screenshot utility for debugging headless ---
def take_debug_screenshot(page, step_name, batch_num=None):
    """Take screenshot for debugging headless issues"""
    try:
        # Create screenshots directory if not exists
        screenshot_dir = "debug_screenshots"
        os.makedirs(screenshot_dir, exist_ok=True)
        
        # Generate filename with timestamp and step
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        batch_info = f"_batch{batch_num}" if batch_num is not None else ""
        
        # Sanitize step_name - remove all characters that are invalid for Windows filenames
        # Invalid chars: < > : " / \ | ? *
        sanitized_step = re.sub(r'[<>:"/\\|?*\[\]@#$%^&(){}]', '_', step_name)
        # Replace multiple underscores with single underscore
        sanitized_step = re.sub(r'_+', '_', sanitized_step)
        # Remove leading/trailing underscores
        sanitized_step = sanitized_step.strip('_')
        
        filename = f"{timestamp}_{sanitized_step}{batch_info}.png"
        filepath = os.path.join(screenshot_dir, filename)
        
        # Take screenshot
        page.screenshot(path=filepath, full_page=True)
        print(f"[SCREENSHOT] Captured: {filepath}")
        return filepath
    except Exception as e:
        print(f"[SCREENSHOT ERROR] Failed to capture {step_name}: {e}")
        return None

# --- Enhanced page loading and chunk error handling ---
def wait_for_react_app_load(page, max_wait_seconds=60):
    """Wait for React app to fully load and handle chunk loading errors"""
    start_time = time.time()
    reload_count = 0
    max_reloads = 2  # Limit reload attempts
    
    while (time.time() - start_time) < max_wait_seconds:
        try:
            # Check for chunk loading errors in console
            console_errors = []
            
            def handle_console(msg):
                if msg.type == 'error' and 'chunk' in msg.text.lower():
                    console_errors.append(msg.text)
                    print(f"[CONSOLE ERROR] {msg.text}")
            
            page.on('console', handle_console)
            
            # Wait for network to be idle
            page.wait_for_load_state('networkidle', timeout=15000)
            
            # Check if React components are loaded
            react_loaded = page.evaluate("""
                () => {
                    // Check if main container exists
                    const container = document.querySelector('.w-full');
                    if (!container) return false;
                    
                    // Check if React select components are present
                    const selects = document.querySelectorAll('[id*="react-select"]');
                    if (selects.length < 3) return false;
                    
                    // Check if radio buttons are present
                    const radios = document.querySelectorAll('input[type="radio"]');
                    if (radios.length < 2) return false;
                    
                    return true;
                }
            """)
            
            if react_loaded:
                print("[REACT] App components loaded successfully")
                return True
            
            # If chunk errors detected, reload page (but limit retries)
            if console_errors and reload_count < max_reloads:
                reload_count += 1
                print(f"[REACT] Chunk loading errors detected, reloading... (attempt {reload_count}/{max_reloads})")
                page.reload(wait_until='domcontentloaded')
                time.sleep(3)
                continue
            elif reload_count >= max_reloads:
                print("[REACT ERROR] Max reload attempts reached, chunk loading failed")
                return False
            
        except Exception as e:
            print(f"[REACT] Loading check failed: {e}")
            
        time.sleep(2)
    
    print("[REACT] Warning: App may not be fully loaded")
    return False

def robust_element_interaction(page, selector, action='click', text=None, max_retries=3):
    """Robust element interaction with retries and better error handling"""
    for attempt in range(max_retries):
        try:
            # Wait for element to be attached
            element = page.wait_for_selector(selector, timeout=30000)
            
            # Wait for element to be stable
            time.sleep(0.5)
            
            # Scroll element into view
            element.scroll_into_view_if_needed()
            time.sleep(0.3)
            
            if action == 'click':
                element.click()
                print(f"[INTERACT] Clicked: {selector}")
            elif action == 'fill' and text:
                element.click()
                element.fill('')
                time.sleep(0.2)
                element.type(text, delay=random.uniform(50, 100))
                print(f"[INTERACT] Filled: {selector} with '{text}'")
            
            return True
            
        except Exception as e:
            print(f"[INTERACT] Attempt {attempt + 1} failed for {selector}: {e}")
            if attempt < max_retries - 1:
                time.sleep(2)
                # Take screenshot on failure
                take_debug_screenshot(page, f"interaction_failed_{attempt+1}_{selector.replace('#', '').replace('[', '').replace(']', '')}")
            else:
                return False
    
    return False

# --- Cloudflare handling & stealth helpers for headless ---
def _is_cloudflare_challenge(page):
    try:
        content = page.content().lower()
        indicators = [
            'checking your browser',
            'just a moment',
            'cloudflare',
            'cf-browser-verification',
            'challenge-running',
            'attention required'
        ]
        if any(ind in content for ind in indicators):
            return True
        try:
            if page.locator('#cf-challenge-running, #challenge-stage, div[id*="challenge"], div[class*="challenge"]').first.is_visible(timeout=500):
                return True
        except Exception:
            pass
    except Exception:
        pass
    return False

def wait_for_cloudflare_clearance(page, max_wait_ms: int = 15000):  # Reduced from 120000 to 30000
    start = time.time()
    while (time.time() - start) * 1000 < max_wait_ms:
        if not _is_cloudflare_challenge(page):
            break
        try:
            page.wait_for_load_state('networkidle', timeout=5000)  # Reduced from 8000 to 5000
        except Exception:
            pass
        time.sleep(random.uniform(0.5, 1.5))  # Reduced from 1.5-3.5 to 0.5-1.5
    # small settle wait - REMOVED: excessive delay
    # Just check if page is loaded
    try:
        page.wait_for_load_state('domcontentloaded', timeout=3000)  # Reduced from 8000 to 3000
    except Exception:
        pass

def main():
    with sync_playwright() as p:
        headless_env = os.getenv("HEADLESS", "1").strip().lower() in ("1", "true", "yes", "y")
        
        print(f"[INIT] Running in {'HEADLESS' if headless_env else 'GUI'} mode")
        print(f"[INIT] Screenshots will be saved to: debug_screenshots/")
        
        # Check if we have saved session state
        storage_state_file = "browser_state.json"
        storage_state = None
        
        if os.path.exists(storage_state_file):
            print(f"[SESSION] ✓ Loading saved browser state: {storage_state_file}")
            storage_state = storage_state_file
        else:
            print("[SESSION ERROR] ✗ No saved state found!")
            print("[SESSION] Please run first: python pl-final-noheadless-fixed.py --save-session")
            print("[SESSION] This will open a browser where you can manually pass Cloudflare")
            return
        
        # Use Firefox with saved session
        browser = p.firefox.launch(
            headless=False, #headless_env
            firefox_user_prefs={
                'dom.webdriver.enabled': False,
                'useAutomationExtension': False,
                'general.platform.override': 'Win32',
                'general.useragent.override': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0'
            },
            args=['--width=800', '--height=600'] if not headless_env else []
        )
        
        context = browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
            locale='id-ID',
            timezone_id='Asia/Jakarta',
            is_mobile=False,
            has_touch=False,
            device_scale_factor=1.0,
            color_scheme='light',
            storage_state=storage_state,  # Load saved session
            extra_http_headers={
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
                'Accept-Language': 'id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7',
                'Accept-Encoding': 'gzip, deflate, br',
                'DNT': '1',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
        )
        
        page = context.new_page()
        
        # Firefox-specific stealth
        page.add_init_script("""
            // Minimal stealth for Firefox
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        """)
        
        page.set_default_timeout(20000)
        page.set_default_navigation_timeout(20000)
        
        # Read last completed batch
        last_completed_batch = read_last_completed_batch()
        last_sublist_index = read_last_sublist_index()
        
        # Validation: Check if sublist index is within bounds
        if last_sublist_index >= len(years):
            print(f"[VALIDATION] Error: sublist_index ({last_sublist_index}) exceeds available sublists ({len(years)})")
            print(f"[VALIDATION] Available sublists: 0 to {len(years)-1}")
            print(f"[VALIDATION] Resetting to sublist 0...")
            last_sublist_index = 0
            save_last_sublist_index(0)
        
        print(f"[INIT] Starting from sublist {last_sublist_index}, batch {last_completed_batch}")
        print(f"[INIT] Current sublist contains years: {years[last_sublist_index]}")
        
        # Navigate to page
        print("[INIT] Navigating to BPS export-import page...")
        page.goto(url, wait_until="domcontentloaded")
        
        # IMPORTANT: Add human-like behavior after page load (REDUCED)
        print("[INIT] Simulating human behavior...")
        time.sleep(random.uniform(2, 3))  # Reduced from 3-6 to 2-3
        
        # Scroll randomly to simulate human
        page.evaluate("""
            () => {
                window.scrollTo(0, Math.random() * 200);
            }
        """)
        time.sleep(random.uniform(1, 2))  # Reduced from 2-4 to 1-2
        
        # Move mouse randomly
        page.mouse.move(random.randint(100, 500), random.randint(100, 500))
        time.sleep(random.uniform(0.5, 1))  # Reduced from 1-3 to 0.5-1
        
        # Enhanced initial loading
        app_loaded = wait_for_react_app_load(page, max_wait_seconds=90)
        
        if not app_loaded:
            print("[INIT ERROR] ✗ React app failed to load!")
            print("[INIT ERROR] This usually means:")
            print("  1. Cloudflare is blocking the request")
            print("  2. Session has expired or is invalid")
            print("  3. IP has been banned")
            print("\n[SOLUTION] Please run: python pl-final-noheadless-fixed.py --save-session")
            print("[SOLUTION] To create a fresh session with your new IP")
            take_debug_screenshot(page, "init_load_failed")
            browser.close()
            return
        
        # No additional delay after React app loads successfully
        print("[INIT] ✓ React app loaded successfully, proceeding immediately")
        wait_for_cloudflare_clearance(page)
        
        # Check if still blocked by Cloudflare
        content = page.content()
        if 'cloudflare' in content.lower() and ('blocked' in content.lower() or 'attention required' in content.lower()):
            print("[ERROR] ✗ Still blocked by Cloudflare!")
            print("[ERROR] Session might be expired or IP changed")
            print("[ERROR] Please re-run: python pl-final-noheadless-fixed.py --save-session")
            take_debug_screenshot(page, "cloudflare_blocked")
            browser.close()
            return
        
        print("[INIT] ✓ Successfully loaded page, Cloudflare passed!")
        
        # Process sublists
        while last_sublist_index < len(years):
            current_years = years[last_sublist_index]
            print(f"\n[SUBLIST {last_sublist_index}] Processing sublist with years: {current_years}")
            
            # Process batches for this sublist
            for urutan_batch, batch in enumerate(hs_batches[last_completed_batch:], start=last_completed_batch):
                # Random delay before starting batch (simulate human break)
                if urutan_batch > 0:
                    delay = random.uniform(20, 40)
                    print(f"[BATCH {urutan_batch}] Waiting {delay:.1f}s before starting (human simulation)...")
                    time.sleep(delay)
                
                print(f"\n[BATCH {urutan_batch}] Starting batch processing")
                start_time = time.time()
                
                try:
                    result = process_batch(page, batch, current_years)
                    
                    # Check if batch was skipped due to no data
                    if result.get("status") == "SKIP":
                        print(f"\n[BATCH {urutan_batch}] ⏭️  Skipped - {result.get('reason')}")
                        print(f"[BATCH {urutan_batch}] HS Codes: {result.get('hs_codes')}")
                        print(f"[BATCH {urutan_batch}] No database upload needed, continuing to next batch...")
                        
                        # Save progress and continue to next batch
                        save_last_completed_batch(urutan_batch + 1)
                        
                        # Still need delay and page reload for next batch
                        delay = random.uniform(30, 60)
                        print(f"[BATCH {urutan_batch}] Waiting {delay:.1f}s before next batch...")
                        time.sleep(delay)
                        
                        # Reload page for next batch
                        print("[INFO] Reloading page for next batch...")
                        page.reload(wait_until="domcontentloaded")
                        try:
                            page.wait_for_load_state('networkidle', timeout=20000)
                        except Exception:
                            pass
                        
                        reload_success = wait_for_react_app_load(page, max_wait_seconds=60)
                        if not reload_success:
                            print("[ERROR] ✗ Page reload failed - React app not loading")
                            print("[ERROR] Session might have expired, stopping scraper")
                            break
                        
                        wait_for_cloudflare_clearance(page)
                        time.sleep(random.uniform(2, 4))
                        page.evaluate("() => { window.scrollTo(0, Math.random() * 100); }")
                        time.sleep(random.uniform(1, 2))
                        print("[INFO] Page reloaded successfully.")
                        
                        # Continue to next iteration
                        continue
                    
                    # Normal processing for batches with data
                    print(f"\n[BATCH {urutan_batch}] Processing data tables...")
                    
                    # Test database connection
                    DB_CONFIG = {
                        'host': 'ap-southeast-2.sql.xata.sh',
                        'port': 5432,
                        'database': 'data-naam',
                        'user': 'fplm7j',
                        'password': 'xau_3niz3fnTNlo8RzoMfEgvM7uvmA2idtxC2'
                    }
                    
                    try:
                        test_conn = psycopg2.connect(**DB_CONFIG)
                        test_conn.close()
                        print("[DB] Connection test successful")
                    except Exception as conn_err:
                        print(f"[ERROR] Connection test failed: {conn_err}")
                        continue
                    
                    # Process VALUE table (Nilai US$)
                    print("\n[TABLE] Processing VALUE table (Nilai US$)")
                    table_html = result["table_html"]
                    success_val = dbprocess_and_upload_table(table_html, 'data_export_val_bps', 'value')
                    
                    # Process QUANTITY table (Berat KG)
                    print("\n[TABLE] Processing QUANTITY table (Berat KG)")
                    table_html_quantity = result["table_html_quantity"]
                    success_quan = dbprocess_and_upload_table(table_html_quantity, 'data_export_qty_bps', 'quantity')
                    
                    if success_val and success_quan:
                        print(f"\n[BATCH {urutan_batch}] Completed successfully in {time.time() - start_time:.2f}s")
                        print(f"  ✓ Value data uploaded to data_export_val_bps")
                        print(f"  ✓ Quantity data uploaded to data_export_qty_bps")
                    elif success_val:
                        print(f"\n[BATCH {urutan_batch}] Partially completed - only value data uploaded")
                    elif success_quan:
                        print(f"\n[BATCH {urutan_batch}] Partially completed - only quantity data uploaded")
                    else:
                        print(f"\n[BATCH {urutan_batch}] Failed to upload both tables after 3 retry attempts")
                        print("\n" + "="*80)
                        print("⚠️  CRITICAL ERROR: Database upload failed after all retry attempts!")
                        print("⚠️  To prevent wasted resources, the script will now stop.")
                        print("⚠️  Please check your database connection and try again later.")
                        print("="*80)
                        
                        # Save current progress before stopping
                        save_last_completed_batch(urutan_batch)
                        save_last_sublist_index(last_sublist_index)
                        
                        # Close browser and exit
                        browser.close()
                        sys.exit(1)
                    
                    # Save progress
                    save_last_completed_batch(urutan_batch + 1)
                    
                    # Random delay between batches - INCREASED
                    delay = random.uniform(30, 60)  # Was 5-10, now 30-60
                    print(f"[BATCH {urutan_batch}] Waiting {delay:.1f}s before next batch...")
                    time.sleep(delay)
                    
                    # Reloading the page for new batch
                    print("[INFO] Reloading page for next batch...")
                    page.reload(wait_until="domcontentloaded")
                    try:
                        page.wait_for_load_state('networkidle', timeout=20000)
                    except Exception:
                        pass
                    
                    # Check if reload was successful
                    reload_success = wait_for_react_app_load(page, max_wait_seconds=60)
                    if not reload_success:
                        print("[ERROR] ✗ Page reload failed - React app not loading")
                        print("[ERROR] Session might have expired, stopping scraper")
                        break
                    
                    wait_for_cloudflare_clearance(page)
                    
                    # Add human behavior after reload
                    time.sleep(random.uniform(2, 4))
                    page.evaluate("() => { window.scrollTo(0, Math.random() * 100); }")
                    time.sleep(random.uniform(1, 2))
                    
                    print("[INFO] Page reloaded successfully.")
                    
                except Exception as e:
                    print(f"[ERROR] Batch {urutan_batch} failed: {e}")
                    import traceback
                    traceback.print_exc()
                    
                    # Save current progress before stopping
                    save_last_completed_batch(urutan_batch)
                    save_last_sublist_index(last_sublist_index)
                    
                    print(f"[ERROR] Stopping due to error. Resume will continue from batch {urutan_batch}, sublist {last_sublist_index}")
                    browser.close()
                    return
            
            # After all batches for this sublist are done, move to next sublist
            last_completed_batch = 0
            last_sublist_index += 1
            save_last_sublist_index(last_sublist_index)
            save_last_completed_batch(0)
            print(f"[SUBLIST] Completed sublist {last_sublist_index - 1}, moving to next sublist")
        
        browser.close()
        print("[DONE] Process completed")

if __name__ == "__main__":
    # Check for command line arguments
    if len(sys.argv) > 1 and sys.argv[1] == '--save-session':
        print("[MODE] Running in SESSION SAVE mode")
        save_manual_browser_session()
    else:
        print("[MODE] Running in SCRAPING mode")
        main()