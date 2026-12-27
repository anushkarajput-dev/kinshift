import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

// The applicants screen (specs 008 and 009). Messages are read by keyword
// matching here: these tests need no model key.

/** A panel of a sandbox screen, by its title. */
const panel = (page: Page, title: string) =>
  page.locator("section").filter({ has: page.getByRole("heading", { name: title, exact: true, level: 2 }) });

test("a visitor writes as a new applicant, is told what their answers are compared with, and sees them fill in", async ({ page }) => {
  await page.goto("/applicants");
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  await expect(page.getByText(/^No applicants yet\./)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/so are the questions and the checklist/)).toBeVisible();

  await page.getByRole("button", { name: "Write as a new applicant" }).click();
  const chat = panel(page, "Chat");
  const { applicant_notice: notice } = await (await page.request.get("/api/me")).json();
  expect(notice).toBeTruthy();
  await expect(chat.getByText(notice)).toBeVisible({ timeout: 10_000 }); // before anything is written
  await expect(chat.getByLabel(/^Message/)).toBeFocused();

  await page.keyboard.type("Namaste, kaam chahiye");
  await page.keyboard.press("Enter");
  const applicant = panel(page, "Applicant");
  await expect(applicant.getByRole("heading", { name: "Applicant 1" })).toBeVisible({ timeout: 15_000 });
  await expect(panel(page, "Interviewing").getByText("0 of 7 answered")).toBeVisible();
  await expect(applicant.getByText("Being asked now")).toBeVisible();

  await chat.getByLabel(/^Message/).fill("3 saal");
  await page.keyboard.press("Enter");
  await expect(applicant.getByText("3 years", { exact: true })).toBeVisible({ timeout: 15_000 });
  await expect(panel(page, "Interviewing").getByText("1 of 7 answered")).toBeVisible();
});

/** A whole interview, through the API, before any browser is open. */
async function interviewed(request: APIRequestContext) {
  await request.post("/api/sandbox");
  const { id } = await (await request.post("/api/recruiter/applicants")).json();
  const said = ["Namaste", "5 saal", "1 aur 3", "Sector 45", "din aur raat", "15000 mahina",
    "Pehle dekhungi ki chot kahan lagi hai, phir family ko call karungi", "Unhe seedha bithaungi aur turant ambulance bulaungi"];
  for (const [index, text] of said.entries()) {
    await request.post("/api/chat/messages", { data: { person_id: id, text, client_message_id: `interview-${index}` } });
    await expect.poll(async () => {
      const [found] = await (await request.get("/api/applications")).json();
      return found?.answered;
    }, { timeout: 15_000 }).toBe(index);
  }
  return said;
}

// The browser is opened by hand, after the interview: one started here lasts
// thirty seconds on the owner's laptop (CLAUDE.md, "Known problem").
test("a finished interview waits for the owner with its words whole; shortlisting takes one press, closing asks first", async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  const said = await interviewed(request);
  const browser = await playwright.chromium.launch({ channel: process.env.CI ? undefined : "chrome" });
  try {
    const page = await (await browser.newContext({ baseURL, storageState: await request.storageState() })).newPage();
    await page.goto("/applicants");
    const applicant = panel(page, "Applicant");
    await expect(applicant.getByText("First situation")).toBeVisible({ timeout: 15_000 });
    for (const words of said.slice(6)) await expect(applicant.locator("blockquote").getByText(words, { exact: true })).toBeVisible();
    await expect(applicant.getByText(/^Checked by keyword matching\./).first()).toBeVisible();
    await expect(page.getByText(/\d+ of \d+ found/)).toHaveCount(0);

    await applicant.getByRole("button", { name: "Shortlist" }).click();
    await expect(panel(page, "Shortlisted").getByText("Applicant 1")).toBeVisible({ timeout: 10_000 });
    await expect(applicant.getByRole("button", { name: "Shortlist" })).toHaveCount(0);

    await applicant.getByRole("button", { name: "Close" }).click();
    const dialog = page.getByRole("alertdialog");
    await expect(dialog.getByText("Applicant 1 is not told.", { exact: false })).toBeVisible();
    await dialog.getByRole("button", { name: "Close the application" }).click();
    await expect(panel(page, "Closed").getByText("Applicant 1")).toBeVisible({ timeout: 10_000 });
    await expect(applicant.locator("[data-action]")).toHaveCount(0);
  } finally {
    await browser.close();
    await request.dispose();
  }
});

// The application is made up here (the sandbox is real), so nothing waits for
// a conversation.
const ID = "00000000-0000-4000-8000-000000000201";
const PERSON = { id: "00000000-0000-4000-8000-000000000202", name: "Applicant 1" };
const BODY = "🙏 Pehle dekhungi chot lagi hai kya";
const READY = {
  id: ID, person: PERSON, stage: "ready", stage_label: "Ready for you", asked: null,
  facts: [{ question: "experience", label: "Experience", state: "answered", said: "5 years", value: 5 }],
  answered: 7, of: 7, opened_at: "2026-01-05T09:00:00+00:00", finished_at: "2026-01-05T09:20:00+00:00", decided_at: null,
  chat: { person_id: PERSON.id, name: PERSON.name, held: false, can_take_over: true, can_write: false },
  checked: { state: "checked", label: "Checked by keyword matching", by: "keywords", caution: "Keyword matching looks for words." },
  actions: ["shortlist", "close"],
};
const FULL = {
  ...READY,
  questions: [{
    question: "situation_1", label: "First situation", asked: "Aap kya karenge?", times_asked: 1, state: "answered", said: "In their own words",
    messages: [{ id: 7, body: BODY, at: "2026-01-05T09:18:00+00:00" }], found: "1 of 2 found",
    checklist: [
      { item: "a", says: "Says they would check.", mark: "found", mark_label: "Found", quote: { text: "dekhungi chot", message_id: 7, start: 8, end: 21 } },
      { item: "b", says: "Says they would call.", mark: "not_found", mark_label: "No words found", quote: null },
    ],
  }],
};

async function withOneReady(page: Page) {
  await page.route("**/api/applications", (route) => route.fulfill({ json: [READY] }));
  await page.route(`**/api/applications/${ID}`, (route) => route.fulfill({ json: FULL }));
  await page.goto("/applicants");
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  await expect(page.getByRole("button", { name: "Shortlist" })).toBeVisible({ timeout: 15_000 });
}

test("pressing a quote lights those words in the message, and the page recommends neither decision", async ({ page }) => {
  await withOneReady(page);
  await page.getByRole("button", { name: /Says they would check/ }).click();
  await expect(page.locator("blockquote mark")).toHaveText("dekhungi chot");
  await expect(page.locator("blockquote")).toHaveText(BODY); // still whole
  await page.getByRole("button", { name: /Says they would check/ }).click();
  await expect(page.locator("blockquote mark")).toHaveCount(0);
  await expect(page.locator("button.bg-accent:not([aria-current])")).toHaveCount(0);

  await page.route(`**/api/applications/${ID}/shortlist`, (route) =>
    route.fulfill({ status: 409, json: { detail: "This application is already closed." } }));
  await page.getByRole("button", { name: "Shortlist" }).click();
  await expect(page.getByText("This application is already closed. The application has been reloaded.")).toBeVisible();
});

test("at phone width the five tabs fit and the applicants screen does not scroll sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await withOneReady(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false);
  for (const name of ["Sandbox", "Console", "Enquiries", "Care"]) {
    const box = await page.getByRole("link", { name, exact: true }).boundingBox();
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(390);
    expect(box!.height).toBeGreaterThanOrEqual(44);
  }
});
