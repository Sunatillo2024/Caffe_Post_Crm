import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const TOKEN = "dev-token";
const transport = { "X-CafePOS-Token": TOKEN };

async function loginUi(page: Page, pin = "1010") {
  await page.goto("/");
  await expect(page).toHaveURL(/#\/login/);
  for (const digit of pin) {
    await page.getByRole("button", { name: digit, exact: true }).click();
  }
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page).toHaveURL(/#\/(dashboard|admin\/dashboard)/, { timeout: 15_000 });
}

async function apiLogin(request: APIRequestContext, pin = "1010") {
  const response = await request.post("/api/v1/auth/login", {
    headers: transport,
    data: { pin },
  });
  expect(response.status()).toBe(200);
  const body = await response.json();
  return {
    ...transport,
    Authorization: `Bearer ${body.access_token}`,
  };
}

async function ensureShift(request: APIRequestContext, headers: Record<string, string>) {
  const current = await request.get("/api/v1/cash-shifts/current", { headers });
  if ((await current.json()) === null) {
    const opened = await request.post("/api/v1/cash-shifts/open", {
      headers,
      data: { opening_balance_minor: 10_000 },
    });
    expect(opened.status()).toBe(201);
  }
}

async function freeTable(request: APIRequestContext, headers: Record<string, string>) {
  const response = await request.get("/api/v1/tables", { headers });
  const tables = await response.json();
  const table = tables.find((t: { status: string }) => t.status === "available");
  expect(table, "a free table").toBeTruthy();
  return table as { id: number; number: number };
}

test.describe.configure({ mode: "serial" });

test("owner: login → shift → table → product → cash payment → logout", async ({
  page,
  request,
}) => {
  await loginUi(page);

  // A fresh temp database has no catalogue; create one product through the
  // same authenticated API the UI uses.
  const token = await page.evaluate(() =>
    localStorage.getItem("cafepos.session.token"),
  );
  const headers = { ...transport, Authorization: `Bearer ${token}` };
  const productResponse = await request.post("/api/v1/products", {
    headers,
    data: { name: "E2E osh choy", selling_price_minor: 12_000 },
  });
  expect(productResponse.status()).toBe(201);

  await page.locator(".sidebar__nav").getByRole("link", { name: "Финансы" }).click();
  await page.getByPlaceholder("5000").fill("10000");
  await page.getByRole("button", { name: /Открыть смену/ }).click();
  await expect(page.getByText("Текущая касса").first()).toBeVisible();

  await page.locator(".sidebar__nav").getByRole("link", { name: "Заказы" }).click();
  await page.locator(".table-tile").first().click();
  await expect(page).toHaveURL(/#\/tables\/\d+/);
  await expect(page.getByText("Состав заказа")).toBeVisible();

  await page.getByRole("button", { name: /Добавить блюдо/ }).click();
  await expect(page).toHaveURL(/\/select$/);
  await page.locator("button.product-card").first().click();
  await page.getByRole("button", { name: /Завершить выбор/ }).click();

  await page.getByRole("button", { name: /Запросить счёт/ }).click();
  await expect(page).toHaveURL(/\/checkout$/);

  await page.getByRole("button", { name: /Подтвердить и закрыть/ }).click();
  await expect(page.getByText(/Оплата прошла — чек №/)).toBeVisible();
  await page.locator(".modal__foot").getByRole("button", { name: "Закрыть" }).click();
  await expect(page).toHaveURL(/#\/tables$/);

  const firstTable = page.locator(".table-tile").first();
  await expect(firstTable).toContainText("Свободен");

  await page.getByRole("button", { name: "Выйти" }).click();
  await expect(page).toHaveURL(/#\/login/);
});

test("payment replay with the same UUID writes one payment and one receipt", async ({
  request,
}) => {
  const headers = await apiLogin(request);
  await ensureShift(request, headers);

  const productResponse = await request.post("/api/v1/products", {
    headers,
    data: { name: "E2E idempotent choy", selling_price_minor: 1200, stock_mode: "none" },
  });
  expect(productResponse.status()).toBe(201);
  const product = await productResponse.json();

  const table = await freeTable(request, headers);
  const orderResponse = await request.post(`/api/v1/tables/${table.id}/orders`, { headers });
  const order = await orderResponse.json();
  await request.post(`/api/v1/orders/${order.id}/items`, {
    headers,
    data: { product_id: product.id, qty_milli: 1000 },
  });

  const methods = await (await request.get("/api/v1/payment-methods", { headers })).json();
  const cash = methods.find((m: { kind: string }) => m.kind === "cash");

  const before = await (await request.get("/api/v1/cash-register", { headers })).json();
  const payload = { uuid: "e2e-replay-1", method_id: cash.id, amount_minor: 1200 };

  const first = await request.post(`/api/v1/orders/${order.id}/payments`, {
    headers,
    data: payload,
  });
  const replay = await request.post(`/api/v1/orders/${order.id}/payments`, {
    headers,
    data: payload,
  });
  expect(first.status()).toBe(201);
  expect(replay.status()).toBe(201);

  const firstBody = await first.json();
  const replayBody = await replay.json();
  expect(replayBody.receipt.receipt_number).toBe(firstBody.receipt.receipt_number);

  const detail = await (await request.get(`/api/v1/orders/${order.id}`, { headers })).json();
  expect(detail.payments).toHaveLength(1);

  const after = await (await request.get("/api/v1/cash-register", { headers })).json();
  expect(after.expected_balance_minor - before.expected_balance_minor).toBe(1200);
});

test("discount PIN is enforced by the real backend and requested by the UI", async ({
  page,
  request,
}) => {
  const headers = await apiLogin(request);
  await ensureShift(request, headers);

  const pinResponse = await request.put("/api/v1/settings/pos", {
    headers,
    data: { values: { pin: "2468" } },
  });
  expect(pinResponse.status()).toBe(200);

  const productResponse = await request.post("/api/v1/products", {
    headers,
    data: { name: "E2E chegirma choy", selling_price_minor: 1000 },
  });
  const product = await productResponse.json();
  const table = await freeTable(request, headers);
  const order = await (
    await request.post(`/api/v1/tables/${table.id}/orders`, { headers })
  ).json();
  await request.post(`/api/v1/orders/${order.id}/items`, {
    headers,
    data: { product_id: product.id },
  });

  await loginUi(page);
  await page.goto(`/#/tables/${table.id}`);
  await expect(page.getByText("Состав заказа")).toBeVisible();

  await page.getByRole("button", { name: /Применить скидку/ }).click();
  const modal = page.locator(".modal");
  await expect(modal).toBeVisible();
  await modal.locator("input").first().fill("1");
  const pinInput = modal.locator('input[type="password"]');
  await expect(pinInput).toBeVisible();

  await pinInput.fill("0000");
  await modal.getByRole("button", { name: "Применить" }).click();
  await expect(page.locator(".toast").filter({ hasText: /PIN/i })).toBeVisible();

  await pinInput.fill("2468");
  await modal.getByRole("button", { name: "Применить" }).click();
  await expect(modal).not.toBeVisible();
  await expect(page.getByText("Сохранено")).toBeVisible();

  const updated = await (await request.get(`/api/v1/orders/${order.id}`, { headers })).json();
  expect(updated.discount_minor).toBe(100);

  // Leave the table free for any later run.
  await request.post(`/api/v1/orders/${order.id}/cancel`, {
    headers,
    data: { reason: "E2E cleanup" },
  });
});

test("admin session cannot use the POS surface", async ({ page, request }) => {
  await loginUi(page, "0000");
  await expect(page).toHaveURL(/#\/admin\/dashboard/);
  await expect(page.getByRole("link", { name: "Заказы" })).toHaveCount(0);

  await page.goto("/#/tables");
  await expect(page).toHaveURL(/#\/admin\/dashboard/);

  const adminHeaders = await apiLogin(request, "0000");
  const response = await request.get("/api/v1/tables", { headers: adminHeaders });
  expect(response.status()).toBe(403);
  expect((await response.json()).code).toBe("FORBIDDEN");
});

test("an expired session returns the user to login with a notice", async ({ page }) => {
  await loginUi(page);
  await page.evaluate(() => {
    localStorage.setItem("cafepos.session.token", "expired-token");
  });
  await page.reload();

  await expect(page).toHaveURL(/#\/login/);
  await expect(page.getByText("Сессия истекла — войдите снова.")).toBeVisible();
  const token = await page.evaluate(() => localStorage.getItem("cafepos.session.token"));
  expect(token).toBeNull();
});
