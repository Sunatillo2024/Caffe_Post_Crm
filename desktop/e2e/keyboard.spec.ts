// Real-browser regression coverage for the on-screen keyboard: it must open
// for the right fields, type, switch language and never cover the focused
// field or the modal actions it belongs to.
import { expect, test, type Page } from "@playwright/test";

async function loginUi(page: Page, pin = "1010") {
  await page.goto("/");
  await expect(page).toHaveURL(/#\/login/);
  for (const digit of pin) {
    await page.getByRole("button", { name: digit, exact: true }).click();
  }
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page).toHaveURL(/#\/(dashboard|admin\/dashboard)/, { timeout: 15_000 });
}

test("owner types a dish name and price with only the virtual keyboard", async ({ page }) => {
  await loginUi(page);
  await page.goto("/#/products/new");

  const name = page.getByPlaceholder("Например: Капучино");
  await name.click();

  const keyboard = page.getByTestId("virtual-keyboard");
  await expect(keyboard).toBeVisible();
  await expect(page.getByTestId("vk-text")).toBeVisible();

  // RU is the default layout.
  await keyboard.getByRole("button", { name: "й", exact: true }).click();
  await keyboard.getByRole("button", { name: "ц", exact: true }).click();
  await expect(name).toHaveValue("йц");

  // Switching language keeps the typed value and changes the letters.
  await keyboard.getByRole("button", { name: "Английский (EN)", exact: true }).click();
  await keyboard.getByRole("button", { name: "q", exact: true }).click();
  await expect(name).toHaveValue("йцq");

  // The focused field stays above the keyboard.
  const nameBox = await name.boundingBox();
  const keyboardBox = await keyboard.boundingBox();
  expect(nameBox!.y + nameBox!.height).toBeLessThan(keyboardBox!.y);

  // A price field switches to the numeric keypad.
  const price = page.locator(".field").filter({ hasText: "Цена продажи" }).locator("input").first();
  await price.click();
  await expect(page.getByTestId("vk-numeric")).toBeVisible();
  await expect(page.getByTestId("vk-text")).toHaveCount(0);

  await page.getByTestId("vk-numeric").getByRole("button", { name: "5", exact: true }).click();
  await page.getByTestId("vk-numeric").getByRole("button", { name: "0", exact: true }).click();
  await expect(price).toHaveValue("50");

  await page.getByTestId("virtual-keyboard").getByRole("button", { name: "Скрыть", exact: true }).click();
  await expect(page.getByTestId("virtual-keyboard")).toHaveCount(0);
  await expect(price).toHaveValue("50");
});

test("table dialog uses numeric + text keyboards and stays above the keyboard", async ({ page }) => {
  await loginUi(page);
  await page.locator(".sidebar__nav").getByRole("link", { name: "Заказы" }).click();
  await page.locator(".page-head").getByRole("button", { name: "Добавить стол" }).click();

  const modal = page.locator(".modal");
  await expect(modal).toBeVisible();

  // The number field is opened automatically and needs digits only.
  const number = modal.locator('input[inputmode="numeric"]').first();
  await number.click();
  const numeric = page.getByTestId("vk-numeric");
  await expect(numeric).toBeVisible();
  const numberBefore = await number.inputValue();
  await numeric.getByRole("button", { name: "7", exact: true }).click();
  await expect(number).toHaveValue(`${numberBefore}7`);

  // The table name switches to the full keyboard.
  const tableName = modal.getByPlaceholder("Стол у окна");
  await tableName.click();
  const keyboard = page.getByTestId("vk-text");
  await expect(keyboard).toBeVisible();
  await keyboard.getByRole("button", { name: "й", exact: true }).click();
  await expect(tableName).toHaveValue("й");

  // The dialog lifts above the keyboard, so its footer stays clickable.
  const save = modal.getByRole("button", { name: "Сохранить" });
  await expect(save).toBeVisible();
  const saveBox = await save.boundingBox();
  const keyboardBox = await page.getByTestId("virtual-keyboard").boundingBox();
  expect(saveBox!.y + saveBox!.height).toBeLessThanOrEqual(keyboardBox!.y + 1);

  await modal.getByRole("button", { name: "Отмена" }).click();
  await expect(modal).toHaveCount(0);
  await expect(page.getByTestId("virtual-keyboard")).toHaveCount(0);
});

test("admin fills the new-owner form with the virtual keyboard", async ({ page }) => {
  await loginUi(page, "0000");

  await page.getByRole("button", { name: "Новый владелец" }).click();
  const modal = page.locator(".modal");
  await expect(modal).toBeVisible();

  const username = modal.locator("input").first();
  await username.click();
  await expect(page.getByTestId("vk-text")).toBeVisible();
  await page.getByTestId("virtual-keyboard").getByRole("button", { name: "Английский (EN)", exact: true }).click();
  await page.getByTestId("vk-text").getByRole("button", { name: "o", exact: true }).click();
  await page.getByTestId("vk-text").getByRole("button", { name: "w", exact: true }).click();
  await expect(username).toHaveValue("ow");

  const pin = modal.locator("input").nth(1);
  await pin.click();
  await expect(page.getByTestId("vk-numeric")).toBeVisible();
  for (const digit of ["1", "2", "3", "4"]) {
    await page.getByTestId("vk-numeric").getByRole("button", { name: digit, exact: true }).click();
  }
  await expect(pin).toHaveValue("1234");

  await modal.getByRole("button", { name: "Отмена" }).click();
  await expect(modal).toHaveCount(0);
  await expect(page.getByTestId("virtual-keyboard")).toHaveCount(0);
});
