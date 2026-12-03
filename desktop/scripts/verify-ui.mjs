// Renders the real app against a throw-away backend and records visual
// evidence at the four required monitor sizes.
// Run: node scripts/verify-ui.mjs  (backend :8012, Vite :5174, seeded temp DB)
import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const outDir = join(__dirname, "..", "..", "docs", "screenshots", "verification");
const WEB = "http://localhost:5174";
const API = "http://127.0.0.1:8012/api/v1";
const transport = { "X-CafePOS-Token": "dev-token", "Content-Type": "application/json" };
const viewports = [
  { width: 1280, height: 720 },
  { width: 1366, height: 768 },
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
];

async function api(method, path, body, auth) {
  const response = await fetch(API + path, {
    method,
    headers: { ...transport, ...(auth ? { Authorization: `Bearer ${auth}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await response.text();
  let payload = null;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = text;
  }
  if (!response.ok) {
    throw new Error(`${method} ${path} -> ${response.status}: ${text}`);
  }
  return payload;
}

async function waitFor(url) {
  for (let i = 0; i < 80; i += 1) {
    try {
      const response = await fetch(url);
      if (response.ok) return;
    } catch {
      // not up yet
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`${url} did not become ready`);
}

async function seed() {
  const tag = Date.now().toString(36);
  const login = await api("POST", "/auth/login", { pin: "1010" });
  const auth = login.access_token;
  const currentShift = await api("GET", "/cash-shifts/current", undefined, auth);
  if (!currentShift) await api("POST", "/cash-shifts/open", { opening_balance_minor: 50_000 }, auth);

  const products = [];
  for (const [name, price] of [
    ["Osh", 28_000],
    ["Choy", 5_000],
    ["Non", 3_000],
  ]) {
    products.push(
      await api("POST", "/products", { name: `${name} ${tag}`, selling_price_minor: price }, auth),
    );
  }

  const tables = await api("GET", "/tables", undefined, auth);
  const available = tables.filter((table) => table.status === "available");
  const openTable = available[0];
  const paidTable = available[1];

  const openOrder = await api("POST", `/tables/${openTable.id}/orders`, undefined, auth);
  await api("POST", `/orders/${openOrder.id}/items`, { product_id: products[0].id, qty_milli: 2000 }, auth);
  await api("POST", `/orders/${openOrder.id}/items`, { product_id: products[1].id }, auth);

  const paidOrder = await api("POST", `/tables/${paidTable.id}/orders`, undefined, auth);
  const paidOrderWithItem = await api(
    "POST",
    `/orders/${paidOrder.id}/items`,
    { product_id: products[0].id },
    auth,
  );
  const methods = await api("GET", "/payment-methods", undefined, auth);
  const cash = methods.find((method) => method.kind === "cash");
  await api(
    "POST",
    `/orders/${paidOrder.id}/payments`,
    {
      uuid: `ui-inspection-paid-${tag}`,
      method_id: cash.id,
      amount_minor: paidOrderWithItem.total_minor,
      received_minor: paidOrderWithItem.total_minor,
    },
    auth,
  );

  return {
    auth,
    productId: products[0].id,
    openTableId: openTable.id,
    paidTableId: paidTable.id,
    receiptNumber: (await api("GET", "/receipts/latest", undefined, auth)).receipt_number,
  };
}

function collectChecks() {
  const doc = document.documentElement;
  const body = document.body;
  const viewportWidth = window.innerWidth;
  const overflowing = [];
  for (const element of document.querySelectorAll("body *")) {
    const rect = element.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    if (rect.right > viewportWidth + 1 || rect.left < -1) {
      overflowing.push({
        tag: element.tagName.toLowerCase(),
        className: typeof element.className === "string" ? element.className.slice(0, 80) : "",
        text: (element.textContent || "").trim().slice(0, 60),
        left: Math.round(rect.left),
        right: Math.round(rect.right),
      });
    }
  }
  const tinyText = [];
  for (const element of document.querySelectorAll("body *")) {
    if (element.children.length > 0) continue;
    const text = (element.textContent || "").trim();
    if (!text) continue;
    const size = parseFloat(getComputedStyle(element).fontSize);
    if (size < 11) tinyText.push({ text: text.slice(0, 50), size });
  }
  return {
    horizontalOverflow: doc.scrollWidth > doc.clientWidth + 1 || body.scrollWidth > body.clientWidth + 1,
    scrollWidth: doc.scrollWidth,
    clientWidth: doc.clientWidth,
    elementsOutsideViewport: overflowing.slice(0, 12),
    tinyText: tinyText.slice(0, 12),
  };
}

function toastOverlap() {
  const toast = document.querySelector(".toast");
  if (!toast) return null;
  const toastRect = toast.getBoundingClientRect();
  const overlapping = [];
  for (const button of document.querySelectorAll("button, a, input")) {
    if (toast.contains(button)) continue;
    const rect = button.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    const intersects =
      rect.left < toastRect.right &&
      rect.right > toastRect.left &&
      rect.top < toastRect.bottom &&
      rect.bottom > toastRect.top;
    if (intersects) {
      overlapping.push({
        tag: button.tagName.toLowerCase(),
        text: (button.textContent || button.getAttribute("aria-label") || "").trim().slice(0, 40),
      });
    }
  }
  return { visible: toastRect.width > 0, overlapping: overlapping.slice(0, 10) };
}

await waitFor("http://127.0.0.1:8012/openapi.json");
await waitFor(WEB);
const data = await seed();
mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ channel: "chrome", headless: true });
const report = {
  generated_at: new Date().toISOString(),
  base_url: WEB,
  backend: API,
  viewports: [],
  findings: [],
};

const pages = [
  ["01-dashboard", "/"],
  ["02-tables", "/tables"],
  ["03-table-order", `/tables/${data.openTableId}`],
  ["04-product-selection", `/tables/${data.openTableId}/select`],
  ["05-checkout", `/tables/${data.openTableId}/checkout`],
  ["06-receipt", "/receipt"],
  ["07-pos", "/pos"],
  ["08-products", "/products"],
  ["09-product-editor", `/products/${data.productId}/edit`],
  ["10-inventory", "/inventory"],
  ["11-stock-in", "/inventory/stock-in"],
  ["12-expenses", "/expenses"],
  ["13-cash-shift", "/cash"],
  ["14-reports", "/reports"],
  ["15-settings", "/settings"],
  ["16-telegram", "/settings/telegram"],
];

for (const viewport of viewports) {
  const size = `${viewport.width}x${viewport.height}`;
  const dir = join(outDir, size);
  mkdirSync(dir, { recursive: true });
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1 });
  const page = await context.newPage();
  const consoleErrors = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => consoleErrors.push(`pageerror: ${error.message}`));

  await page.goto(`${WEB}/#/login`, { waitUntil: "networkidle" });
  await page.screenshot({ path: join(dir, "00-login.png") });

  // Keyboard check on the login keypad.
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  const focused = await page.evaluate(() => {
    const element = document.activeElement;
    return {
      tag: element?.tagName.toLowerCase() ?? null,
      text: (element?.textContent || "").trim().slice(0, 40),
      visibleOutline: element ? getComputedStyle(element).outlineStyle !== "none" : false,
    };
  });

  await page.evaluate((token) => {
    localStorage.setItem("cafepos.session.token", token);
  }, data.auth);
  await page.reload({ waitUntil: "networkidle" });

  const screens = [];
  for (const [name, path] of pages) {
    await page.goto(`${WEB}/#${path}`, { waitUntil: "networkidle" });
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(dir, `${name}.png`) });
    screens.push({ name, path, ...(await page.evaluate(collectChecks)) });
  }

  // Dialog overlap and keyboard dismissal at this viewport.
  await page.goto(`${WEB}/#/tables/${data.openTableId}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Chegirma qo'llash/ }).click();
  await page.waitForTimeout(250);
  await page.screenshot({ path: join(dir, "17-discount-dialog.png") });
  const dialog = await page.evaluate(() => {
    const element = document.querySelector(".modal");
    if (!element) return null;
    const rect = element.getBoundingClientRect();
    return {
      fitsViewport:
        rect.left >= 0 &&
        rect.top >= 0 &&
        rect.right <= window.innerWidth + 1 &&
        rect.bottom <= window.innerHeight + 1,
      width: Math.round(rect.width),
      height: Math.round(rect.height),
    };
  });
  await page.keyboard.press("Escape");
  const dialogClosedWithEscape = await page.locator(".modal").count() === 0;

  report.viewports.push({
    viewport,
    screens,
    focusedAfterTwoTabs: focused,
    discountDialog: dialog,
    dialogClosedWithEscape,
    consoleErrors,
  });
  await context.close();
}

// A deliberate error toast on the POS page to prove it does not cover controls.
{
  const auth = data.auth;
  await api("POST", "/cash-shifts/close", { counted_closing_minor: 0 }, auth);
}
const context = await browser.newContext({ viewport: viewports[0], deviceScaleFactor: 1 });
const page = await context.newPage();
await page.goto(`${WEB}/#/login`, { waitUntil: "networkidle" });
await page.evaluate((token) => localStorage.setItem("cafepos.session.token", token), data.auth);
await page.reload({ waitUntil: "networkidle" });
await page.goto(`${WEB}/#/tables/${data.openTableId}/checkout`, { waitUntil: "networkidle" });
await page.getByRole("button", { name: /To'lovni tasdiqlash/ }).click();
await page.locator(".toast").first().waitFor({ timeout: 5000 }).catch(() => {});
await page.waitForTimeout(200);
await page.screenshot({ path: join(outDir, "1280x720", "18-toast-over-controls.png") });
report.toast_over_pos = await page.evaluate(toastOverlap);
await context.close();

writeFileSync(join(outDir, "ui-report.json"), JSON.stringify(report, null, 2));
await browser.close();
console.log(`Wrote ${join(outDir, "ui-report.json")}`);
