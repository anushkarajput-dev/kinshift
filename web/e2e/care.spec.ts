import { expect, test, type Page } from "@playwright/test";

// The care screen (specs 010 and 011). Nothing here needs a model key.

/** A panel of a sandbox screen, by its title. */
const panel = (page: Page, title: string) =>
  page.locator("section").filter({ has: page.getByRole("heading", { name: title, exact: true, level: 2 }) });

test("the two buttons say what they started, and a family that was asked is on the page", async ({ page }) => {
  await page.goto("/care");
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  const problem = page.getByRole("button", { name: "A caregiver reports a problem" });
  await expect(problem).toBeVisible({ timeout: 15_000 });
  await problem.click();
  await expect(page.getByText(/visit is about to end\. Their report opens here when it does\./)).toBeVisible();

  await page.getByRole("button", { name: "Ask a family now" }).click();
  // It is asked, or the API says why not (a family is not asked at night).
  await expect(panel(page, "Asked once a week").getByRole("listitem").first()
    .or(page.locator("[role=alert]").first())).toBeVisible({ timeout: 10_000 });
});

// The visit ends and is reported on before any browser is open: one started
// here lasts thirty seconds on the owner's laptop (CLAUDE.md, "Known problem").
test("a problem is shown letter for letter, and its case opens on the console", async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  await request.post("/api/sandbox");
  const visit = await (await request.post("/api/demo/care-problem")).json();
  type Row = { id: string; state: string; shift: { id: string } };
  let report: Row | undefined;
  await expect.poll(async () => {
    const reports: Row[] = await (await request.get("/api/reports")).json();
    report = reports.find((one) => one.shift.id === visit.shift_id);
    return report?.state;
  }, { timeout: 60_000 }).toBe("problem");
  const full = await (await request.get(`/api/reports/${report!.id}`)).json();
  const words: string = full.questions.flatMap((one: { said: string[] }) => one.said)[0];
  expect(words).toBeTruthy();

  const browser = await playwright.chromium.launch({ channel: process.env.CI ? undefined : "chrome" });
  try {
    const page = await (await browser.newContext({ baseURL, storageState: await request.storageState() })).newPage();
    await page.goto("/care");
    await panel(page, "Visits").getByRole("button", { name: new RegExp(`with ${visit.caregiver}`) }).filter({ hasText: "Passed to you" }).click();
    const detail = panel(page, "Visit");
    await expect(detail.getByRole("heading", { name: `${full.caregiver.name} with ${full.shift.client}` })).toBeVisible({ timeout: 10_000 });
    expect(await detail.locator("blockquote").first().textContent()).toBe(words);
    await expect(detail.getByText("Waiting for you on the console")).toBeVisible();
    await expect(detail.getByRole("button")).toHaveCount(0); // a record, not an inbox

    await detail.getByRole("link", { name: "Open the case" }).click();
    await expect(page).toHaveURL(new RegExp(`/console#case=${full.case.id}`));
    await expect(panel(page, "Case").getByText(words, { exact: true }).first()).toBeVisible({ timeout: 10_000 });
  } finally {
    await browser.close();
    await request.dispose();
  }
});

test("at phone width the care screen does not scroll sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/care");
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  await expect(page.getByRole("button", { name: "Ask a family now" })).toBeVisible({ timeout: 15_000 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
});
