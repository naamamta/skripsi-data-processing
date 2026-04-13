const { chromium } = require("playwright");

const TARGET_URL = "https://www.bps.go.id/id/exim";
const hs_master = "./hs/HSCode_Master.xlsx";

async function run() {
  console.log("Launching browser...");

  // Launch browser with settings that help avoid bot detection
  const browser = await chromium.launch({
    headless: false, // Keep non-headless for better compatibility
    args: [
      "--disable-blink-features=AutomationControlled",
      "--disable-web-security",
      "--disable-features=IsolateOrigins,site-per-process",
    ],
  });

  // Create context with realistic viewport and user agent
  const context = await browser.newContext({
    viewport: { width: 1080, height: 768 },
    userAgent:
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.5735.199 Safari/537.36",
  });

  const page = await context.newPage();

  // Bypass automation detection
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "webdriver", {
      get: () => undefined,
    });
  });

  try {
    console.log("Navigating to page...");
    // Navigate with a longer timeout
    const response = await page.goto(TARGET_URL, {
      waitUntil: "load",
      timeout: 30000,
    });

    // If we get a response, log its status
    if (response) {
      console.log(`Initial response status: ${response.status()}`);
    }

    // Wait for a few seconds to see if Cloudflare challenge appears
    await page.waitForTimeout(5000);

    // Check current page title
    const title = await page.title();
    console.log(`Current page title: "${title}"`);

    // If we're still on a Cloudflare page, wait longer
    if (
      title.includes("Just a moment") ||
      title.includes("Cloudflare") ||
      title === ""
    ) {
      console.log("Detected Cloudflare challenge. Waiting for resolution...");
      await page.waitForTimeout(15000);
    }

    // Try to get the page title again after waiting
    const finalTitle = await page.title();
    console.log(`Final page title: "${finalTitle}"`);

    // Log the final URL
    const finalUrl = page.url();
    console.log(`Final URL: ${finalUrl}`);

    // Check if we have a successful response
    if (response && response.ok()) {
      console.log(`Successfully visited ${TARGET_URL}`);
    } else {
      console.log("Page visit may not have been successful");
    }
  } catch (error) {
    console.error("Error during page visit:", error.message);
    try {
      // Try to get page info even after error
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
    // Don't close the browser immediately to allow inspection
    // await page.waitForTimeout(30000);
    // await browser.close();
  }
}

run();
