from playwright.sync_api import sync_playwright
from more_itertools import divide
import pandas as pd
import time 
import psycopg2
import os
import random


#inisialisasi kode hs
hs_master = pd.read_excel("HSCode_Sample.xlsx", dtype={'HS Code':str})
hs_master['HS Code'] = hs_master['HS Code'].apply('{:0>8}'.format) # pertahankan angka nol di awal kodenya

# rename juga kolomnya untuk memudahkan
hs_master.rename(columns={'Description (2022-now)': 'Description'}, inplace=True)
hs_master.rename(columns={'HS Code': 'HS_10'}, inplace=True)


# karena ada lebih dari 1700 produk, maka perlu dipecah menjadi beberapa batch
# setiap batch maksimal 20 produk, dengan jumlah batch 87
hs_10_list = hs_master['HS_10'].tolist()
#hs_batches = [list(batch) for batch in divide(87, hs_10_list)] # di websitenya bps, maksimal bisa input 20 produk dalam sekali pencarian
hs_batches = [list(batch) for batch in divide(2, hs_10_list)] # untuk testing, kita bagi menjadi batch 2 produk dulu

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
    if os.path.exists("py/last_completed_batch.txt"):
        with open("py/last_completed_batch.txt", "r") as file:
            return int(file.read().strip())
    return 0

#next, we need to create a function to save the last completed batch index
def save_last_completed_batch(index):
    with open("py/last_completed_batch.txt","w") as file:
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

def process_batch(page, batch):
    """Process a single batch of HS codes"""
    print(f"Processing batch with {len(batch)} HS codes")
    
    # Simple retry logic
    for attempt in range(3):
        try:
            # Navigate to page if not already there
            if not page.url.endswith('/exim'):
                page.goto(url, wait_until="domcontentloaded")
                time.sleep(random.uniform(3, 5))
            
            # Find the main container using correct CSS class selector
            container = page.locator('.w-full').first
            container.wait_for(state="visible", timeout=15000)
            label_intro = page.locator('//*[@id="ss"]/div[1]/div/div').first
            label_intro.wait_for(state="visible", timeout=15000)
            print("The page is now loaded perfectly!!")
            
            # Select data type - using CSS selector for ID
            data_choice = page.locator('#jenis-radio-2')
            data_choice.click()
            time.sleep(random.uniform(0.5, 1.5))
            
            # Select aggregation type - using CSS selector for ID
            agregasi_input = page.locator('#react-select-filter-agregasi-input')
            agregasi_input.click()
            time.sleep(0.5)
            agregasi_input.fill("Menurut Kode HS")
            time.sleep(0.5)
            page.keyboard.press("Enter")
            time.sleep(random.uniform(0.5, 1.5))
            
            # Select HS type - using CSS selector for ID
            jenishs_input = page.locator('#react-select-filter-jenishs-input')
            jenishs_input.click()
            time.sleep(0.5)
            jenishs_input.fill("HS Full")
            time.sleep(0.5)
            page.keyboard.press("Enter")
            
            time.sleep(random.uniform(0.5, 1.5))
            
            # Input year - use the original XPath approach
            print("looking for year input path!!")
            
            # input_field.fill('')  # Clear previous input
            for yrs in years[1]:
                input_field = page.locator('#react-select-5-input')
                # input_field.click()
                # time.sleep(0.5)
                input_field.fill(yrs)
                time.sleep(0.5)
                # Try different methods for Enter key
                page.keyboard.press("ArrowDown")
                page.keyboard.press("Enter")
                # page.click('body')  # Click outside to close any dropdown
                page.keyboard.press("Escape")
                time.sleep(random.uniform(0.5, 1.5))
            # container.click()
            
            # Input HS codes - use the original XPath approach
            print("looking for hs input path!!")
            #input_field_hs = page.locator('xpath=/html/body/div[2]/div[2]/div[2]/div[1]/div/div[2]/div[4]/div[2]/div/div/div[1]/div[2]/input')
            input_field_hs = None
            for i in range(10,15):
                try:
                    temp_input = page.locator(f'#react-select-{i}-input')
                    if temp_input.is_visible():
                        input_field_hs = temp_input
                        print(f"Found HS input field with ID react-select-{i}-input")
                        break
                except:
                    continue
            if input_field_hs:
                for hsc in batch:
                    input_field_hs.click()
                    time.sleep(0.5)
                    input_field_hs.fill(hsc)
                    time.sleep(random.uniform(2, 4))              
                    page.keyboard.press("ArrowDown")
                    page.keyboard.press("Enter")
            
                            
            # Create table
            create_table = page.locator('//*[@id="ss"]/div[2]/div[9]/button')
            create_table.click()
            print("Data has been submitted, waiting for table to load...")
            
            # Wait for table to load
            print("Identifying table")
            time.sleep(random.uniform(3, 6))
            table = page.locator('xpath=//*[@id="ss"]/div[3]/div/div[2]')
            table.wait_for(state="visible", timeout=15000)
            
            print("Table found and loaded successfully!")
            print("starting new batch and reloading the page")
            page.reload(wait_until="domcontentloaded")
            return table
            
        except Exception as e:
            print(f"Attempt {attempt + 1} failed: {e}")
            if attempt < 2:
                print("Retrying...")
                time.sleep(random.uniform(3, 6))
                try:
                    page.reload(wait_until="domcontentloaded")
                    time.sleep(random.uniform(2, 4))
                except Exception as reload_error:
                    print(f"Reload error: {reload_error}")
                    # Try navigating directly instead of reload
                    page.goto(url, wait_until="domcontentloaded")
                    time.sleep(random.uniform(2, 4))
            else:
                raise Exception("Failed to process batch after 3 attempts")

def main():
    with sync_playwright() as p:
        # Simple browser setup
        browser = p.chromium.launch(
            headless=False,
            args=['--disable-blink-features=AutomationControlled']
        )
        
        context = browser.new_context(
            viewport={'width': 1366, 'height': 768},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        )
        
        page = context.new_page()
        
        # Simple stealth
        page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined,
            });
        """)
        
        # Read last completed batch
        last_completed_batch = read_last_completed_batch()
        
        # Navigate to page
        print("Navigating to BPS export-import page...")
        page.goto(url, wait_until="domcontentloaded")
        time.sleep(random.uniform(3, 5))
        
        # Process batches
        for urutan_batch, batch in enumerate(hs_batches[last_completed_batch:], start=last_completed_batch):
            print("=" * 60)
            print(f"Starting batch: {urutan_batch}")
            start_time = time.time()
            
            try:
                table = process_batch(page, batch)
                print(f"Batch {urutan_batch} completed successfully in {time.time() - start_time:.2f} seconds")
                
                # Save progress
                save_last_completed_batch(urutan_batch + 1)
                
                # Random delay between batches
                time.sleep(random.uniform(5, 10))
                
            except Exception as e:
                print(f"Failed to process batch {urutan_batch}: {e}")
                break
        
        browser.close()

if __name__ == "__main__":
    main()