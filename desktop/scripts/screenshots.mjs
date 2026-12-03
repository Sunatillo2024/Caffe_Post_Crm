// Captures design-evidence screenshots of every CafePOS screen at 1366×768.
// Run: npm run screenshots  (requires the Vite dev server on :5173)
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const outDir = join(__dirname, "..", "..", "docs", "screenshots");
mkdirSync(outDir, { recursive: true });

const screens = [
  { name: "01-dashboard", path: "/" },
  { name: "02-tables", path: "/tables" },
  { name: "03-table-order", path: "/tables/4" },
  { name: "04-product-selection", path: "/tables/4/select" },
  { name: "05-checkout", path: "/tables/4/checkout" },
  { name: "06-receipt", path: "/receipt" },
  { name: "07-inventory", path: "/inventory" },
  { name: "08-stock-in", path: "/inventory/stock-in" },
  { name: "09-product-editor", path: "/products/6/edit" },
  { name: "10-expenses", path: "/expenses" },
  { name: "11-cash-shift", path: "/cash" },
  { name: "12-reports", path: "/reports" },
  { name: "13-telegram", path: "/settings/telegram" },
  { name: "14-settings", path: "/settings" },
  { name: "15-pos", path: "/pos" },
];

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1366, height: 768 }, deviceScaleFactor: 1 });

for (const s of screens) {
  await page.goto(`http://localhost:5173/#${s.path}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(350);
  await page.screenshot({ path: join(outDir, `${s.name}.png`) });
  console.log(`✓ ${s.name}.png  (${s.path})`);
}

await browser.close();
console.log("Done.");
