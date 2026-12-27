import { expect, test, type Page } from "@playwright/test";

/** A region of a sandbox screen, by its title. */
const panel = (page: Page, title: string) =>
  page.locator("section").filter({ has: page.getByRole("heading", { name: title, exact: true, level: 2 }) });

// Spec 003, check 24.
test("one press brings an offer; saying yes confirms the visitor and the family is told", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Cancel the next shift" }).click();

  await expect(page.getByText(/^You are .+, a caregiver\. This is your phone\.$/)).toBeVisible({ timeout: 30_000 });
  const bubbles = page.locator(".device ol li");
  await expect(bubbles).toHaveCount(1, { timeout: 30_000 }); // the real offer

  await page.locator(".device .quick button").first().click(); // the one-tap yes
  await expect(page.getByRole("heading", { name: "The shift is yours." })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("The family was told:")).toBeVisible();
  await expect(bubbles).toHaveCount(3); // offer, yes, confirmation
  await expect(page.getByRole("link", { name: "See every step" })).toHaveAttribute("href", "/sandbox");
});

// Spec 003, check 25, and the first of the cases in 3.2.
test("with no sandbox, the sandbox page offers to start one, and then shows the agency", async ({ page }) => {
  await page.goto("/sandbox");
  await expect(page.getByRole("heading", { name: "You have no sandbox yet" })).toBeVisible();

  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  await expect(page.getByText("Sandbox started")).toBeVisible({ timeout: 30_000 });
  await expect(panel(page, "Shifts").locator("li").first()).toBeVisible();
});

test("a cancelled shift is refilled on the sandbox screen, with the reason shown", async ({ page }) => {
  await page.goto("/sandbox");
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  await page.getByRole("button", { name: "A caregiver cancels" }).click();

  await expect(page.getByText("Replacement confirmed").first()).toBeVisible({ timeout: 80_000 });
  await expect(page.getByText("Confirmed", { exact: true })).toHaveCount(1);
});

test("at phone width neither page scrolls sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/", "/sandbox"]) {
    await page.goto(path);
    const sideways = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(sideways, path).toBe(false);
  }
});

test("a long unbroken message does not stretch the page", async ({ page }) => {
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/sandbox");
    if (width === 390) await page.getByRole("button", { name: "Start a new sandbox" }).click();
    await page.getByLabel(/^Message from/).fill("https://example.com/" + "unbrokenword".repeat(20));
    await page.getByRole("button", { name: "Send" }).click();
    await expect(panel(page, "Chat").locator("ol li")).not.toHaveCount(0);
    await expect(page.getByText("Message received").first()).toBeVisible();
    const sideways = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(sideways, `at ${width}px`).toBe(false);
  }
});

// DESIGN.md, "Motion": somebody who has asked for less motion gets the same
// states, at once.
test("with reduced motion asked for, nothing on the landing page moves, and the demo still runs", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await page.getByRole("button", { name: "Cancel the next shift" }).click();
  await expect(page.locator(".device ol li")).toHaveCount(1, { timeout: 30_000 });
  await page.locator(".device .quick button").first().click();
  for (let look = 0; look < 10; look++) {
    expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    await page.waitForTimeout(100);
  }
});

test("the time in “How a shift gets refilled” is the visitor’s to move", async ({ page }) => {
  await page.goto("/");
  const time = page.getByRole("slider", { name: "Time" });
  await time.scrollIntoViewIfNeeded();
  await expect(page.getByRole("button", { name: "Play again" })).toBeVisible({ timeout: 15_000 }); // it plays once
  await expect(time).toHaveAttribute("aria-valuetext", "8:47 pm. The family hears who is coming.");
  await expect(page.locator("#how .moment[data-on]")).toHaveCount(await page.locator("#how .moment").count());

  await time.press("Home");
  await expect(time).toHaveAttribute("aria-valuetext", "8:39 pm. Nothing has happened yet.");
  await expect(page.locator("#how .moment[data-on]")).toHaveCount(0);
  await time.press("ArrowRight");
  await expect(page.locator("#how .moment[data-on]")).toHaveText(["Savita H.: Kal nahi aa paungi"]);
});

test("the tablet shows the screen that is pointed at, and opens it", async ({ page }) => {
  await page.goto("/");
  const band = page.locator("section").filter({ hasText: "Now see the agency’s side." });
  const tab = band.locator('.tablet [aria-current="page"]');
  await expect(tab).toHaveText("Sandbox");
  const enquiries = band.locator("li").getByRole("link", { name: "Enquiries" });
  await enquiries.scrollIntoViewIfNeeded();
  const at = (await enquiries.boundingBox())!;
  await page.mouse.move(at.x + 20, at.y + 20, { steps: 5 }); // a real mouse never arrives in one jump
  await page.mouse.move(at.x + 40, at.y + 24, { steps: 5 });
  await expect(tab).toHaveText("Enquiries");
  await band.locator("li").getByRole("link", { name: "Owner’s console" }).focus();
  await expect(tab).toHaveText("Owner’s console");
  // The page moves under a mouse left resting on a name. Only a mouse that
  // moves is pointing at something.
  await page.mouse.wheel(0, -60);
  await page.waitForTimeout(500);
  await expect(tab).toHaveText("Owner’s console");
  await band.locator(".tablet > a").click();
  await expect(page).toHaveURL(/\/console$/);
});

// Seen in full-page screenshots: the headline was gone. It had one animation on
// a narrow window and another on a wide one, so crossing the line replayed it.
test("the headline arrives once: turning a tablet does not take it away", async ({ page }) => {
  const seen = () => page.locator("h1 .bubble").evaluateAll((all) => all.map((bubble) => getComputedStyle(bubble).opacity));
  await page.setViewportSize({ width: 820, height: 1180 });
  await page.goto("/");
  await expect.poll(seen).toEqual(["1", "1"]);
  for (const [width, height] of [[1180, 820], [820, 1180]]) {
    await page.setViewportSize({ width, height });
    expect(await seen(), `just after turning to ${width} wide`).toEqual(["1", "1"]);
  }
});

// Seen in a screenshot: on a tablet held upright, the chat was drawn over the
// steps. Its box had no height, so this looks at what is drawn and not the box.
test("nothing on the tablet is drawn over anything else", async ({ page }) => {
  for (const width of [390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.locator(".tablet")).toBeVisible();
    const over = await page.evaluate(() => {
      const part = (words: string) => [...document.querySelectorAll(".tablet section")].filter((s) => s.textContent?.includes(words)).at(-1)!;
      const steps = part("Every step").getBoundingClientRect();
      return [...part("Write as").querySelectorAll("*")]
        .map((element) => element.getBoundingClientRect())
        .some((r) => r.width && r.height && r.left < steps.right - 1 && r.right > steps.left + 1 && r.top < steps.bottom - 1 && r.bottom > steps.top + 1);
    });
    expect(over, `at ${width} wide`).toBe(false);
  }
});

test("the day across the top of the sandbox has every shift on it, and slides", async ({ page }) => {
  await page.goto("/sandbox");
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  // Not any row: the board shows grey ones while it waits for the shifts.
  const rows = panel(page, "Shifts").locator("li[data-shift]");
  await expect(rows.first()).toBeVisible();
  await expect(page.locator(".day-rings")).toHaveCount(await rows.count());
  const place = () => page.locator(".day-track").evaluate((track) => new DOMMatrix(getComputedStyle(track).transform).e);
  const before = await place();
  await expect.poll(place, { timeout: 10_000 }).toBeLessThan(before - 1);
});

// The tabs once showed "Looking for your sandbox…" between two screens.
test("going from screen to screen keeps the sandbox on the page", async ({ page }) => {
  await page.goto("/sandbox");
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  await expect(page.getByText("Sandbox started")).toBeVisible({ timeout: 30_000 });
  await page.evaluate(() => {
    const lost = () => document.body.innerText.includes("Looking for your sandbox");
    new MutationObserver(() => { if (lost()) document.documentElement.dataset.lost = "yes"; })
      .observe(document.body, { childList: true, subtree: true, characterData: true });
  });
  const screens = page.getByRole("navigation", { name: "Screens" });
  for (const [link, here] of [["Owner’s console", "Waiting for you"], ["Enquiries", "Open"], ["Sandbox", "Shifts"]]) {
    await screens.getByRole("link", { name: link }).click();
    await expect(page.getByRole("heading", { name: here, exact: true, level: 2 })).toBeVisible();
    await expect(screens.locator('[aria-current="page"]')).toHaveText(link);
  }
  expect(await page.evaluate(() => document.documentElement.dataset.lost)).toBeUndefined();
});
