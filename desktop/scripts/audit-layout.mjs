// Layout audit: verifies every screen fits 1366×768 without horizontal overflow,
// checks console errors, and reports per-screen metrics.
import { chromium } from "playwright";

const screens = [
  { name: "dashboard", path: "/" },
  { name: "tables", path: "/tables" },
  { name: "table-order", path: "/tables/4" },
  { name: "product-selection", path: "/tables/4/select" },
  { name: "checkout", path: "/tables/4/checkout" },
  { name: "receipt", path: "/receipt" },
  { name: "inventory", path: "/inventory" },
  { name: "stock-in", path: "/inventory/stock-in" },
  { name: "product-editor", path: "/products/6/edit" },
  { name: "expenses", path: "/expenses" },
  { name: "cash-shift", path: "/cash" },
  { name: "reports", path: "/reports" },
  { name: "telegram", path: "/settings/telegram" },
  { name: "settings", path: "/settings" },
  { name: "pos", path: "/pos" },
];

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1366, height: 768 } });

let failures = 0;
const consoleErrors = [];

page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
page.on("pageerror", (e) => consoleErrors.push(String(e)));

for (const s of screens) {
  await page.goto(`http://localhost:5173/#${s.path}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(250);
  const metrics = await page.evaluate(() => {
    const doc = document.documentElement;
    const body = document.body;
    // Collect elements that overflow the viewport horizontally
    const overflowers = [];
    for (const el of document.querySelectorAll("*")) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && (r.right > window.innerWidth + 1 || r.left < -1)) {
        const cls = (el.className && typeof el.className === "string") ? el.className.split(" ").slice(0, 2).join(".") : el.tagName;
        overflowers.push(`${el.tagName.toLowerCase()}${cls ? "." + cls : ""}@${Math.round(r.right)}`);
      }
    }
    return {
      scrollWidth: doc.scrollWidth,
      innerWidth: window.innerWidth,
      scrollHeight: doc.scrollHeight,
      innerHeight: window.innerHeight,
      overflowers: [...new Set(overflowers)].slice(0, 8),
      pageScrollable: body.scrollWidth > window.innerWidth,
    };
  });
  const hOverflow = metrics.scrollWidth > metrics.innerWidth + 1;
  const bad = hOverflow;
  if (bad) failures++;
  const tag = bad ? "FAIL" : "ok";
  console.log(
    `${tag}  ${s.name.padEnd(19)} page ${metrics.scrollWidth}x${metrics.scrollHeight} ` +
    (bad ? `OVERFLOW: ${metrics.overflowers.join(", ")}` : ""),
  );
}

const uniqueErrors = [...new Set(consoleErrors)];
console.log("\nConsole errors:", uniqueErrors.length ? "\n" + uniqueErrors.join("\n") : "none");
if (failures > 0 || uniqueErrors.length > 0) process.exit(1);
console.log("AUDIT PASSED");
await browser.close();
