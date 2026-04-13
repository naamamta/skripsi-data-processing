const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const XLSX = require("xlsx");
const { Client } = require("pg");

const TARGET_URL = "https://www.bps.go.id/id/exim";
const HS_MASTER_PATH = path.resolve(__dirname, "hs", "HSCode_Master.xlsx");
const PROGRESS_FILE = path.resolve(__dirname, "last_completed_batch.txt");
const MONTH_COLUMNS = [
  "[01] Januari",
  "[02] Februari",
  "[03] Maret",
  "[04] April",
  "[05] Mei",
  "[06] Juni",
  "[07] Juli",
  "[08] Agustus",
  "[09] September",
  "[10] Oktober",
  "[11] November",
  "[12] Desember",
];
const YEAR_GROUPS = [
  ["2014", "2015", "2016", "2017", "2018"],
  ["2019", "2020", "2021", "2022", "2023"],
];
const ACTIVE_YEARS = YEAR_GROUPS[1];
const HS_BATCH_COUNT = 87;
const RETRY_DELAY_MS = 5000;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function divideIntoBatches(list, parts) {
  if (!Array.isArray(list) || list.length === 0) {
    return [];
  }
  const n = Math.max(1, parts);
  const minSize = Math.floor(list.length / n);
  const remainder = list.length % n;
  const batches = [];
  let start = 0;
  for (let i = 0; i < n; i += 1) {
    const extra = i < remainder ? 1 : 0;
    const end = start + minSize + extra;
    if (start < list.length) {
      batches.push(list.slice(start, end));
    }
    start = end;
  }
  return batches;
}

function normalizeHsCode(value) {
  const code = String(value || "").trim();
  if (!code) {
    return "";
  }
  return code.padStart(8, "0");
}

function loadHsBatches() {
  if (!fs.existsSync(HS_MASTER_PATH)) {
    throw new Error(`HS master file tidak ditemukan di ${HS_MASTER_PATH}`);
  }
  const workbook = XLSX.readFile(HS_MASTER_PATH);
  const sheetName = workbook.SheetNames[0];
  const sheet = workbook.Sheets[sheetName];
  const rows = XLSX.utils.sheet_to_json(sheet, { defval: "" });
  const hsCodes = rows
    .map((row) => normalizeHsCode(row["HS Code"] || row.HS_10))
    .filter((code) => code);
  return divideIntoBatches(hsCodes, HS_BATCH_COUNT);
}

function readLastCompletedBatch() {
  if (!fs.existsSync(PROGRESS_FILE)) {
    return 0;
  }
  const content = fs.readFileSync(PROGRESS_FILE, "utf8").trim();
  const parsed = parseInt(content, 10);
  return Number.isNaN(parsed) ? 0 : parsed;
}

function saveLastCompletedBatch(index) {
  fs.writeFileSync(PROGRESS_FILE, String(index), "utf8");
}

function repeatList(list, times) {
  const result = [];
  for (let i = 0; i < times; i += 1) {
    result.push(...list);
  }
  return result;
}

function loadEnvValue(key) {
  if (process.env[key]) {
    return process.env[key];
  }
  const envPath = path.resolve(__dirname, ".env.local");
  if (!fs.existsSync(envPath)) {
    return undefined;
  }
  const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
  for (const line of lines) {
    const match = line.match(/^\s*([^#=\s]+)\s*=\s*(.*)\s*$/);
    if (match && match[1] === key) {
      let value = match[2].trim();
      if (
        (value.startsWith("\"") && value.endsWith("\"")) ||
        (value.startsWith("'") && value.endsWith("'"))
      ) {
        value = value.slice(1, -1);
      }
      return value;
    }
  }
  return undefined;
}

function getPostgresConnectionString() {
  return (
    process.env.POSTGRES_ENDPOINT ||
    process.env.POSTGRES_endpoint ||
    loadEnvValue("POSTGRES_ENDPOINT") ||
    loadEnvValue("POSTGRES_endpoint")
  );
}

function chunkArray(list, size) {
  const chunks = [];
  for (let i = 0; i < list.length; i += size) {
    chunks.push(list.slice(i, i + size));
  }
  return chunks;
}

function quoteIdentifier(identifier) {
  return `"${identifier.replace(/"/g, '""')}"`;
}

function aggregateColumns(rows, columnNames) {
  const columnMap = new Map();
  const orderedColumns = [];
  columnNames.forEach((name, idx) => {
    if (!columnMap.has(name)) {
      columnMap.set(name, []);
      orderedColumns.push(name);
    }
    columnMap.get(name).push(idx);
  });

  const aggregatedRows = rows.map((row) => {
    return orderedColumns.map((name) => {
      const indices = columnMap.get(name);
      const firstValue = row[indices[0]];
      if (typeof firstValue === "number") {
        return indices.reduce((sum, index) => {
          const value = row[index];
          return sum + (typeof value === "number" ? value : 0);
        }, 0);
      }
      return firstValue;
    });
  });

  return { columns: orderedColumns, rows: aggregatedRows };
}

async function closeBanner(page) {
  const banner = page.locator(
    "xpath=/html/body/div[6]/div/div/div/div/div/div/div/div[2]/button"
  );
  try {
    await banner.click({ timeout: 5000 });
  } catch (error) {
    // Banner mungkin sudah tertutup.
  }
}

async function findElementWithRetry(
  page,
  selector,
  { retries = 3, timeout = 5000, locatorType = "css" } = {}
) {
  for (let attempt = 0; attempt < retries; attempt += 1) {
    try {
      const locator =
        locatorType === "xpath"
          ? page.locator(`xpath=${selector}`)
          : page.locator(selector);
      await locator.first().waitFor({ timeout });
      return locator.first();
    } catch (error) {
      console.log(
        `Percobaan ${attempt + 1}: Element ${selector} tidak ditemukan, me-refresh halaman...`
      );
      await page.goto(TARGET_URL, { waitUntil: "load" });
      await sleep(timeout);
      await closeBanner(page);
    }
  }
  throw new Error(
    `Element ${selector} tidak ditemukan setelah ${retries} kali percobaan.`
  );
}

async function processBatchWithRetry(page, batch, retries = 4) {
  for (let attempt = 0; attempt < retries; attempt += 1) {
    try {
      await closeBanner(page);
      const container = await findElementWithRetry(page, ".w-full", {
        retries: 1,
        timeout: 5000,
        locatorType: "css",
      });

      const dataChoice = container.locator('xpath=.//*[@id="jenis-radio-1"]');
      await dataChoice.scrollIntoViewIfNeeded();
      await dataChoice.click();

      const agregasiInput = container.locator(
        'xpath=.//input[@id="react-select-filter-agregasi-input"]'
      );
      await agregasiInput.click();
      await agregasiInput.fill("");
      await agregasiInput.type("Menurut Kode HS", { delay: 120 });
      await agregasiInput.press("Enter");

      const jenisInput = container.locator(
        'xpath=.//*[@id="react-select-filter-jenishs-input"]'
      );
      await jenisInput.click();
      await jenisInput.fill("");
      await jenisInput.type("HS Full", { delay: 120 });
      await jenisInput.press("Enter");

      const yearInput = page.locator(
        "xpath=/html/body/div[2]/div[2]/div[2]/div[1]/div/div[2]/div[3]/div/div/div/div[1]/div[2]/input"
      );
      await yearInput.click();
      await yearInput.fill("");
      await yearInput.type("2023", { delay: 120 });
      await yearInput.press("Enter");
      await sleep(2000);
      await container.click();

      const hsInput = page.locator(
        "xpath=/html/body/div[2]/div[2]/div[2]/div[1]/div/div[2]/div[4]/div[2]/div/div/div[1]/div[2]/input"
      );

      for (const code of batch) {
        await hsInput.click();
        await hsInput.fill("");
        await hsInput.type(code, { delay: 120 });
        await sleep(4000);
        await hsInput.press("Enter");
      }

      await yearInput.click();
      await page.keyboard.press("Backspace");
      await sleep(200);
      for (const year of ACTIVE_YEARS) {
        await yearInput.type(year, { delay: 120 });
        await yearInput.press("Enter");
      }

      await sleep(300);
      const createButton = container.locator(
        'xpath=.//*[@id="ss"]/div[2]/div[9]/button'
      );
      await createButton.evaluate((button) => button.click());

      console.log("Identifying table");
      const tableLocator = page.locator(
        'xpath=//*[@id="ss"]/div[3]/div/div[2]'
      );
      await tableLocator.waitFor({ timeout: 9000 });
      await sleep(4000);
      return tableLocator;
    } catch (error) {
      console.log(
        `Percobaan ${attempt + 1}: Elemen tidak ditemukan, merefresh halaman...`
      );
      await page.goto(TARGET_URL, { waitUntil: "load" });
      await sleep(RETRY_DELAY_MS);
      await closeBanner(page);
    }
  }
  throw new Error("Gagal menemukan elemen setelah beberapa percobaan.");
}

async function parsePivotTable(tableLocator) {
  const pvtContainer = tableLocator.locator(".pvtUi");
  const pvtOutput = pvtContainer.locator(".pvtOutput");
  const table = pvtOutput.locator(".pvtTable");
  const headerRowsLocator = table.locator("thead tr");
  const headerRowCount = await headerRowsLocator.count();
  if (headerRowCount < 3) {
    throw new Error("Struktur tabel pivot tidak sesuai harapan.");
  }

  const countriesHeader = headerRowsLocator.nth(0);
  const monthsHeader = headerRowsLocator.nth(2);

  const countryEntries = [];
  const countryNodes = await countriesHeader.locator(".pvtColLabel").all();
  for (const node of countryNodes) {
    const name = (await node.innerText()).trim();
    const colspanAttr = await node.getAttribute("colspan");
    const colspan = colspanAttr ? parseInt(colspanAttr, 10) : 0;
    if (name && colspan > 0) {
      countryEntries.push([name, colspan]);
    }
  }

  const headersCol = [];
  const monthNodes = await monthsHeader.locator("th").all();
  for (let i = 1; i < monthNodes.length; i += 1) {
    const text = (await monthNodes[i].innerText()).trim();
    if (text) {
      headersCol.push(text);
    }
  }
  headersCol.push("Total");

  const tbodyRows = await table.locator("tbody tr").all();
  const trElementsExceptLast =
    tbodyRows.length > 0 ? tbodyRows.slice(0, -1) : [];

  const bodyData = [];
  const tahun = [];
  const kodeHs = [];

  for (const tr of trElementsExceptLast) {
    const thNodes = await tr.locator("th").all();
    if (thNodes.length >= 2) {
      const firstTh = thNodes[0];
      const secondTh = thNodes[1];
      const firstText = (await firstTh.innerText()).trim();
      const secondText = (await secondTh.innerText()).trim();
      const rowspanAttr = await firstTh.getAttribute("rowspan");
      const rowspan = rowspanAttr ? parseInt(rowspanAttr, 10) : 1;
      for (let i = 0; i < rowspan; i += 1) {
        tahun.push(firstText);
      }
      kodeHs.push(secondText);
    } else if (thNodes.length === 1) {
      const text = (await thNodes[0].innerText()).trim();
      if (text) {
        kodeHs.push(text);
      }
    }

    const tdNodes = await tr.locator("td").all();
    const rowValues = [];
    const limit = tdNodes.length > 0 ? tdNodes.length - 1 : 0;
    for (let idx = 0; idx < limit; idx += 1) {
      const cellText = (await tdNodes[idx].innerText()).trim();
      if (!cellText) {
        rowValues.push(0);
      } else {
        const sanitized = cellText.replace(/,/g, "");
        const numericValue = Number(sanitized);
        rowValues.push(Number.isFinite(numericValue) ? numericValue : 0);
      }
    }
    bodyData.push(rowValues);
  }

  const countriesCount = countryEntries.length;
  const tahunBaru = repeatList(tahun, countriesCount);
  const kodeHsBaru = repeatList(kodeHs, countriesCount);

  const dfs = [];
  let startIndex = 0;
  for (const [country, colSpan] of countryEntries) {
    const span = Math.max(0, colSpan);
    const endIndex = startIndex + span;
    const columns = headersCol.slice(startIndex, endIndex);
    const rows = bodyData.map((row) =>
      row.slice(startIndex, Math.min(endIndex, row.length))
    );
    dfs.push({ country, columns, rows });
    startIndex = endIndex;
  }

  const dfKosong = [];
  for (const { country, columns, rows } of dfs) {
    if (!rows.length) {
      continue;
    }
    const rowsWithCountry = rows.map((row) => [country, ...row]);
    const aggregated = aggregateColumns(rowsWithCountry, [
      "Country",
      ...columns,
    ]);
    const columnIndex = new Map();
    aggregated.columns.forEach((name, idx) => {
      columnIndex.set(name, idx);
    });

    for (const row of aggregated.rows) {
      const record = {};
      for (const column of ["Country", ...MONTH_COLUMNS]) {
        if (columnIndex.has(column)) {
          record[column] = row[columnIndex.get(column)];
        } else if (column === "Country") {
          record[column] = country;
        } else {
          record[column] = 0;
        }
      }
      dfKosong.push(record);
    }
  }

  if (dfKosong.length !== tahunBaru.length) {
    throw new Error(
      `Data pivot tidak sejajar: ${dfKosong.length} baris vs ${tahunBaru.length} baris.`
    );
  }

  return dfKosong.map((row, index) => ({
    Kode_HS: kodeHsBaru[index] || "",
    Tahun: tahunBaru[index] || "",
    ...row,
  }));
}

async function saveRowsToDatabase(rows) {
  if (!rows.length) {
    console.log("Tidak ada data untuk disimpan.");
    return;
  }
  const connectionString = getPostgresConnectionString();
  if (!connectionString) {
    console.warn(
      "POSTGRES_ENDPOINT tidak ditemukan. Lewati penyimpanan ke database."
    );
    return;
  }

  const client = new Client({
    connectionString,
    ssl: connectionString.includes("sslmode=require")
      ? { rejectUnauthorized: false }
      : undefined,
  });

  await client.connect();
  const columns = Object.keys(rows[0]);
  const quotedColumns = columns.map(quoteIdentifier);

  try {
    const chunkSize = 200;
    const chunks = chunkArray(rows, chunkSize);
    for (const chunk of chunks) {
      const values = [];
      const placeholders = chunk.map((row, rowIndex) => {
        return `(${columns
          .map((column, colIndex) => {
            values.push(row[column]);
            return `$${rowIndex * columns.length + colIndex + 1}`;
          })
          .join(", ")})`;
      });
      const query = `INSERT INTO data_ekspor_cnt_2 (${quotedColumns.join(
        ", "
      )}) VALUES ${placeholders.join(", ")}`;
      await client.query(query, values);
    }
    console.log("Data berhasil disimpan.");
  } catch (error) {
    console.error(`Terjadi kesalahan: ${error.message}`);
  } finally {
    await client.end();
  }
}

async function run() {
  console.log("Launching browser...");

  const browser = await chromium.launch({
    headless: false,
    args: [
      "--disable-blink-features=AutomationControlled",
      "--disable-web-security",
      "--disable-features=IsolateOrigins,site-per-process",
    ],
  });

  const context = await browser.newContext({
    viewport: { width: 1080, height: 768 },
    userAgent:
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.5735.199 Safari/537.36",
  });

  const page = await context.newPage();

  await page.addInitScript(() => {
    Object.defineProperty(navigator, "webdriver", {
      get: () => undefined,
    });
  });

  const hsBatches = loadHsBatches();
  const totalBatches = hsBatches.length;
  let lastCompletedBatch = readLastCompletedBatch();
  if (lastCompletedBatch >= totalBatches) {
    lastCompletedBatch = 0;
  }

  try {
    console.log("Navigating to page...");
    const response = await page.goto(TARGET_URL, {
      waitUntil: "load",
      timeout: 30000,
    });

    if (response) {
      console.log(`Initial response status: ${response.status()}`);
    }

    await page.waitForTimeout(5000);
    let title = await page.title();
    console.log(`Current page title: "${title}"`);

    if (!title || title.includes("Just a moment") || title.includes("Cloudflare")) {
      console.log("Detected Cloudflare challenge. Waiting for resolution...");
      await page.waitForTimeout(15000);
    }

    const finalTitle = await page.title();
    console.log(`Final page title: "${finalTitle}"`);

    const finalUrl = page.url();
    console.log(`Final URL: ${finalUrl}`);

    if (response && response.ok()) {
      console.log(`Successfully visited ${TARGET_URL}`);
    } else {
      console.log("Page visit may not have been successful");
    }

    await closeBanner(page);

    if (!totalBatches) {
      console.log("Tidak ada HS code untuk diproses.");
    }

    for (let index = lastCompletedBatch; index < totalBatches; index += 1) {
      const batch = hsBatches[index];
      console.log("===========================================================================");
      console.log(`Starting batch: ${index}`);
      const startTime = Date.now();

      const tableLocator = await processBatchWithRetry(page, batch);
      const rows = await parsePivotTable(tableLocator);
      await saveRowsToDatabase(rows);

      const elapsedMinutes = (Date.now() - startTime) / 60000;
      console.log(`Batch ke- ${index} Selesai`);
      saveLastCompletedBatch(index + 1);
      console.log(`Selesai dalam ${elapsedMinutes.toFixed(2)} menit`);
      console.log("===========================================================================");

      if (index + 1 >= totalBatches) {
        console.log("Yay bot sudah menyelesaikan semua batch");
        console.log("Scraping telah selesai !!!!");
        break;
      }

      await page.goto(TARGET_URL, { waitUntil: "load" });
      await sleep(2000);
      await closeBanner(page);
    }
  } catch (error) {
    console.error("Error during page visit:", error.message);
    try {
      const title = await page.title();
      console.log(`Page title after error: "${title}"`);
      const url = page.url();
      console.log(`Current URL after error: ${url}`);
    } catch (innerError) {
      console.error(
        "Cannot get page information after error:",
        innerError.message
      );
    }
  } finally {
    console.log(
      "Script execution completed. Browser will remain open for inspection."
    );
  }
}

run();
