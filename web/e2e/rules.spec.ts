import { expect, test, type Page } from "@playwright/test";

// The owner's rules (spec 013). Nothing here needs a model key.

/** A panel of a sandbox screen, by its title. */
const panel = (page: Page, title: string) =>
  page.locator("section").filter({ has: page.getByRole("heading", { name: title, exact: true, level: 2 }) });
const row = (page: Page, title: string) => panel(page, "Rules").getByRole("button", { name: new RegExp(`^${title}( Changed| Not saved)? \\S`) });

async function open(page: Page) {
  await page.context().request.post("/api/sandbox");
  await page.goto("/console");
  await page.getByRole("link", { name: "Rules" }).click();
  await expect(row(page, "Wait between waves")).toBeVisible({ timeout: 15_000 });
}

test("a rule is changed, kept in the history, and put back", async ({ page }) => {
  await open(page);
  await row(page, "Wait between waves").click();
  const field = panel(page, "Rule").getByLabel("Wait between waves").getByRole("textbox");
  await field.fill("12");
  await expect(row(page, "Wait between waves")).toContainText("Not saved");
  await field.press("Enter");
  await expect(row(page, "Wait between waves")).toContainText("Changed");
  await expect(row(page, "Wait between waves")).toContainText("12 minutes");
  const newest = panel(page, "Changes").getByRole("listitem").first();
  await expect(newest).toContainText("Was: 10 minutes");
  await expect(newest).toContainText("Now: 12 minutes");

  await page.getByRole("button", { name: "Put back the original" }).click();
  await expect(field).toHaveValue("10");
  await expect(row(page, "Wait between waves")).not.toContainText("Changed");
  await expect(newest).toContainText("Now: 10 minutes");
});

test("a refusal is the API's own sentence, and what was typed is still there after looking elsewhere", async ({ page }) => {
  await open(page);
  await row(page, "Wait between waves").click();
  const field = panel(page, "Rule").getByLabel("Wait between waves").getByRole("textbox");
  await field.fill("20");
  await page.getByRole("button", { name: "Save this rule" }).click();
  const refusal = panel(page, "Rule").getByRole("alert");
  await expect(refusal).toContainText("3 waves 20 minutes apart take 40 minutes");
  await row(page, "Rate card").click();
  await expect(field).toHaveCount(0);
  await row(page, "Wait between waves").click();
  await expect(field).toHaveValue("20");
  await expect(refusal).toBeVisible();
  const { version } = await (await page.context().request.get("/api/rules")).json();
  expect(version).toBe(0);
});

test("rules changed somewhere else first are not written over", async ({ page }) => {
  await open(page);
  await row(page, "Wait between waves").click();
  const field = panel(page, "Rule").getByLabel("Wait between waves").getByRole("textbox");
  await field.fill("12");
  const elsewhere = await page.context().request.put("/api/rules", { data: { version: 0, rules: { wave_wait: 8 } } });
  expect(elsewhere.ok()).toBe(true);
  await expect(row(page, "Wait between waves")).toContainText("8 minutes", { timeout: 10_000 });
  await page.getByRole("button", { name: "Save this rule" }).click();
  await expect(panel(page, "Rule").getByRole("alert")).toContainText("The rules have changed since you looked.");
  await expect(panel(page, "Rule").getByRole("alert")).toContainText("The rule now: 8 minutes.");
  await expect(field).toHaveValue("12");
  await page.getByRole("button", { name: "Save this rule" }).click(); // having seen them
  await expect(row(page, "Wait between waves")).toContainText("12 minutes");
});

test("a limit, a price taken off and an area switched off are saved as they look", async ({ page }) => {
  await open(page);
  await row(page, "Offers to one caregiver").click();
  await page.getByRole("radio", { name: "A limit" }).check();
  await page.getByRole("textbox", { name: "Offers" }).fill("4");
  await page.getByRole("button", { name: "Save this rule" }).click();
  await expect(row(page, "Offers to one caregiver")).toContainText("4 in any 24 hours");

  await row(page, "Rate card").click();
  await page.getByRole("button", { name: "Take this line off (Night, 12 hours)" }).click();
  await page.getByRole("button", { name: "Save this rule" }).click();
  await expect(row(page, "Rate card")).toContainText("Changed");
  await expect(row(page, "Rate card")).not.toContainText("Night");

  await row(page, "Areas served").click();
  await page.getByRole("switch", { name: "Sector 14" }).uncheck();
  await page.getByRole("button", { name: "Save this rule" }).click();
  await expect(row(page, "Areas served")).toContainText("Changed");
  await expect(row(page, "Areas served")).not.toContainText("Sector 14");
});

// The hours to choose from, and how each is said, are the API's.
test("quiet hours and office hours are picked from the API's own hours", async ({ page }) => {
  await open(page);
  const rule = panel(page, "Rule");
  const hours = (name: string) => rule.getByRole("combobox", { name }).getByRole("option");

  await row(page, "Quiet hours").click();
  await expect(hours("From")).toHaveText(["7 pm", "8 pm", "9 pm", "10 pm", "11 pm"]);
  await expect(hours("Until")).toHaveText(["4 am", "5 am", "6 am", "7 am", "8 am", "9 am"]);
  await rule.getByRole("combobox", { name: "From" }).selectOption("9 pm");
  await rule.getByRole("button", { name: "Save this rule" }).click();
  await expect(row(page, "Quiet hours")).toContainText("9 pm to 6 am");

  await row(page, "Office hours").click();
  await rule.getByRole("combobox", { name: "Opens" }).selectOption("12 pm");
  await rule.getByRole("combobox", { name: "Closes" }).selectOption("6 pm");
  await rule.getByRole("button", { name: "Save this rule" }).click();
  await expect(row(page, "Office hours")).toContainText("12 pm to 6 pm");
  await rule.getByRole("button", { name: "Put back the original" }).click();
  await expect(rule.getByRole("combobox", { name: "Opens" })).toHaveValue("9");
  await expect(row(page, "Office hours")).toContainText("9 am to 7 pm");
  await expect(panel(page, "Changes").getByRole("listitem")).toHaveCount(3);
});

test("on a phone a rule is a sheet, and closing it goes back to its row", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  await row(page, "Wave sizes").click();
  const sheet = page.getByRole("dialog", { name: "Wave sizes" });
  await expect(sheet.getByRole("button", { name: "Close" })).toBeFocused(); // not a field: no keyboard
  await sheet.getByRole("textbox", { name: "Second wave" }).fill("7");
  await sheet.getByRole("button", { name: "Close" }).click();
  await expect(sheet).toHaveCount(0);
  await expect(row(page, "Wave sizes")).toBeFocused();
  await expect(row(page, "Wave sizes")).toContainText("Not saved");
  await row(page, "Wave sizes").click();
  await expect(sheet.getByRole("textbox", { name: "Second wave" })).toHaveValue("7");
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
});
