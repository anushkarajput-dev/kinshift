// Screenshots of the applicants, care and rules screens for the design review
// (DESIGN.md, "Verification"):   node records.mjs [view] [screen]   from web/,
// with the app running on :8765 (or BASE). Writes
// ../.review/<screen>-<state>-<size>-<theme>.png. A view is a name such as
// phone-light, or "all"; a screen is applicants, care or rules.
//
// Four applicants and a caregiver's problem are made through the API first.
// Then each browser only looks, and is closed within thirty seconds (CLAUDE.md,
// "Known problem on this laptop"). A finished report and the weekly answers are
// made up in the browser: at night no family may be asked, so the API has none.
// The rules are changed through the API in a sandbox of their own.
import { chromium } from "@playwright/test";

const BASE = process.env.BASE ?? "http://localhost:8765";
const SIZES = { phone: { width: 390, height: 844 }, laptop: { width: 1280, height: 800 }, desktop: { width: 1440, height: 900 } };
const [only = "all", screen] = process.argv.slice(2);
const VIEWS = Object.entries(SIZES)
  .flatMap(([size, viewport]) => ["light", "dark"].map((theme) => ({ name: `${size}-${theme}`, viewport, theme })))
  .filter((view) => only === "all" || view.name === only);

let cookie = "";
async function call(path, body, method = body === undefined ? "GET" : "POST") {
  const response = await fetch(BASE + path, {
    method,
    headers: { cookie, ...(body ? { "content-type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const set = response.headers.getSetCookie?.()[0];
  if (set) cookie = set.split(";")[0];
  if (!response.ok) throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`);
  return response.json();
}
const post = (path, body = null) => call(path, body, "POST");
const pause = (ms) => new Promise((done) => setTimeout(done, ms));
async function until(what, look, seconds = 60) {
  for (let waited = 0; waited < seconds * 2; waited++) {
    const found = await look();
    if (found) return found;
    await pause(500);
  }
  throw new Error(`gave up waiting for ${what}`);
}

async function write(person, ...said) {
  const answers = async () => (await call(`/api/chat/messages?person_id=${person.id}`)).filter((m) => m.direction === "out").length;
  for (const text of said) {
    const before = await answers();
    await post("/api/chat/messages", { person_id: person.id, text, client_message_id: crypto.randomUUID() });
    await until(`an answer to “${text.slice(0, 30)}”`, async () => (await answers()) > before);
  }
}

const people = [];
let raised, inFull, plain, PLAIN, WEEKS;
async function makeRecords() {
  await post("/api/sandbox");
  for (let n = 0; n < 4; n++) people.push(await post("/api/recruiter/applicants"));
  await Promise.all([
    write(people[0], "Hello, I want to apply", "2 saal", "1", "Sector 14 aur Palam Vihar", "din", "700 per shift", "pata nahi", "kya?", "Unhe seedha bithaungi aur turant ambulance bulaungi"),
    write(people[1], "Namaste", "8 saal", "1, 2 aur 4", "DLF Phase 2", "raat", "18000 mahina", "Mera Aadhaar 1234 5678 9012 hai. Unhe hilaungi nahi, chot dekhungi aur doctor ko call karungi", "Ambulance ko call karungi aur unke saath rahungi"),
    write(people[2], "Namaste", "5 saal", "1 aur 3", "Sector 45", "din aur raat", "15000 mahina",
      "पहले देखूँगी कि चोट कहाँ लगी है, फिर उन्हें बिना हिलाए आराम से लिटाकर परिवार को फ़ोन करूँगी और पूछूँगी कि पास का अस्पताल कौन सा है।", "averyveryverylongunbrokenword".repeat(6) + " और फिर तुरंत एम्बुलेंस को फ़ोन करूँगी"),
    write(people[3], "Namaste, kaam chahiye", "3 saal", "1 aur 3"),
    (async () => {
      const visit = await post("/api/demo/care-problem");
      await until("the problem", async () => (await call("/api/reports")).find((one) => one.shift.id === visit.shift_id)?.state === "problem", 90);
    })(),
  ]);
  await pause(1500);
  const idOf = async (person) => (await call("/api/applications")).find((one) => one.person.id === person.id).id;
  await post(`/api/applications/${await idOf(people[1])}/shortlist`);
  console.log("applicants:", (await call("/api/applications")).map((one) => `${one.person.name} ${one.stage}`).join(", "));
  console.log("reports:", (await call("/api/reports")).map((one) => one.state).join(", "));

  [raised] = await call("/api/reports");
  inFull = await call(`/api/reports/${raised.id}`);
  plain = { ...raised, id: "00000000-0000-4000-8000-000000000301", state: "finished", answered: 3, case_id: null };
  PLAIN = {
    ...inFull, ...plain, case: null,
    questions: inFull.questions.map((one, index) => ({ ...one, answer: index === 2 ? "no" : "yes", said: ["हाँ, सब ठीक रहा"] })),
    note: { state: "sent", why: null, at: raised.shift.ends_at, family: { id: "f", name: "Karan" },
      said: `${raised.caregiver.name} was with ${raised.shift.client}: checked in at 9:10 am, left at 10:10 am. They told us the visit was as usual.` },
  };
  const week = (client, how, more = {}) => ({ id: client, state: "", how, asked_twice: false, client: { id: client, name: client }, family: { id: "f", name: "Neha" }, said: [], case_id: null, ...more });
  WEEKS = [
    week("Mr Bhatia", "Answered: fine", { said: ["Theek hai"] }),
    week("Mrs Gupta", "A problem or a complaint, to the owner", { said: ["Didi achhi hain par kal der se aayi thi, 9 baje ke baad"], case_id: inFull.case.id }),
    week("Mrs Kapoor", "Asked, and not answered yet", { asked_twice: true }),
    week("Mr Das", "Not asked this week: no completed visit for this client in the week"),
  ];
}

/** Three changes of the rules, so that some are changed and there is a history. */
async function makeRules() {
  cookie = ""; // a sandbox of its own
  await post("/api/sandbox");
  const change = (version, rules) => call("/api/rules", { version, rules }, "PUT");
  await change(0, { offer_limit: 4 });
  await change(1, { wave_sizes: [4, 6, 10] });
  await change(2, { quiet_hours: { from: 21 }, rate_card: { night: 1100, full: null } });
}

const panel = (page, title) =>
  page.locator("section").filter({ has: page.getByRole("heading", { name: title, exact: true, level: 2 }) });
const refuse = (status, detail) => (route) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify({ detail }) });

async function look(view, screen, take, sandbox) {
  const browser = await chromium.launch({ channel: process.env.CI ? undefined : "chrome" });
  const context = await browser.newContext({ viewport: view.viewport, colorScheme: view.theme, deviceScaleFactor: 1 });
  if (sandbox) {
    const [name, value] = sandbox.split("=");
    await context.addCookies([{ name, value, url: BASE }]);
  }
  const page = await context.newPage();
  const problems = [];
  page.on("console", (message) => message.type() === "error" && !/401|50[03]|409|422|429/.test(message.text()) && problems.push(message.text()));
  page.on("pageerror", (error) => problems.push(String(error)));
  const shot = async (state) => {
    await page.waitForTimeout(700);
    await page.screenshot({ path: `../.review/${screen}-${state}-${view.name}.png`, fullPage: !(await page.getByRole("dialog").count()) });
    if (await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)) problems.push(`${state}: SIDEWAYS SCROLL`);
  };
  try {
    await take(page, shot);
  } finally {
    await browser.close();
  }
  console.log(view.name, screen, problems.length ? JSON.stringify(problems) : "clean");
}

const row = (page, name) => page.getByRole("button", { name: new RegExp(`^${name}`) });
const applicants = async (page, shot) => {
  await page.goto(`${BASE}/applicants`);
  const applicant = panel(page, "Applicant");
  const open = async (person) => {
    await row(page, person.name).click();
    await applicant.getByRole("heading", { name: person.name }).waitFor({ timeout: 10_000 });
  };
  await open(people[0]);
  await shot("ready");
  await open(people[1]);
  await applicant.locator("button[aria-pressed]").first().click();
  await shot("lit");
  await open(people[2]);
  await shot("long");
  await page.locator('[data-action="close"]').click();
  await page.getByRole("alertdialog").waitFor();
  await shot("close");
  await page.getByRole("button", { name: "Keep it open" }).click();
  await open(people[3]);
  await page.getByRole("button", { name: `Write as ${people[3].name}` }).click();
  await shot("writing");
};
const care = async (page, shot) => {
  await page.goto(`${BASE}/care`);
  const visits = panel(page, "Visits");
  await visits.getByRole("button", { name: /Passed to you/ }).first().click();
  await page.getByText("Waiting for you on the console").waitFor({ timeout: 10_000 });
  await shot("problem");
  await page.route("**/api/reports", (route) => route.fulfill({ json: [plain, raised] }));
  await page.route(`**/api/reports/${plain.id}`, (route) => route.fulfill({ json: PLAIN }));
  await page.route("**/api/weekly-questions", (route) => route.fulfill({ json: WEEKS }));
  await page.reload();
  await visits.getByRole("button", { name: /Report finished/ }).click();
  await page.getByText(/They told us the visit was as usual/).waitFor({ timeout: 10_000 });
  await shot("finished");
  await page.unroute("**/api/reports");
  await page.route("**/api/reports", refuse(500, "Internal Server Error"));
  await page.reload();
  await visits.locator(".text-danger").waitFor({ timeout: 10_000 });
  await shot("failed");
};
const rules = async (page, shot) => {
  // The form is the middle column, or on a phone a sheet over the list.
  const phone = page.viewportSize().width < 1024;
  const form = () => (phone ? page.getByRole("dialog") : panel(page, "Rule"));
  const open = async (title) => {
    if (phone && (await page.getByRole("dialog").count())) await page.getByRole("button", { name: "Close" }).click();
    await panel(page, "Rules").getByRole("button", { name: new RegExp(`^${title}`) }).first().click();
    await form().getByRole("heading", { name: title }).waitFor();
  };
  const save = () => form().getByRole("button", { name: "Save this rule" }).click();
  await page.goto(`${BASE}/rules`);
  await panel(page, "Rules").getByRole("button", { name: /^Wave sizes/ }).waitFor({ timeout: 15_000 });
  if (phone) await shot("list");
  await open("Wave sizes");
  await shot("waves");
  await open("Rate card");
  await shot("rates");
  await open("Areas served");
  await shot("areas");
  await open("Offers to one caregiver");
  await shot("limit");
  await open("Wait between waves");
  await form().getByRole("textbox").fill("20");
  await save();
  await form().getByRole("alert").waitFor({ timeout: 10_000 });
  await shot("refused");
  await form().getByRole("textbox").fill("12");
  await page.route("**/api/rules", (route) => (route.request().method() === "PUT" ? refuse(409, "The rules have changed since you looked. Nothing was saved: look at them again, then make your change.")(route) : route.continue()));
  await save();
  await form().getByText("The rule now:").waitFor({ timeout: 10_000 });
  await shot("stale");
  await open("Quiet hours");
  await shot("hours");
  await page.unroute("**/api/rules");
  await page.route("**/api/rules", refuse(500, "Internal Server Error"));
  await page.reload();
  await panel(page, "Rules").getByRole("alert").waitFor({ timeout: 10_000 });
  await shot("failed");
};
const empty = (screen, words) => async (page, shot) => {
  await page.goto(`${BASE}/${screen}`);
  await page.getByRole("button", { name: "Start a new sandbox" }).click();
  await page.getByText(words).first().waitFor({ timeout: 15_000 });
  await shot("empty");
};

const wanted = (name) => !screen || screen === name;
if (wanted("applicants") || wanted("care")) await makeRecords();
const records = cookie;
if (wanted("rules")) await makeRules();
const TAKES = [
  ["applicants", applicants, /^No applicants yet/, records],
  ["care", care, /^No visit has been reported on yet|^Once a week|Report/, records],
  ["rules", rules, /^No rule has been changed yet/, cookie],
].filter(([name]) => wanted(name));

const jobs = VIEWS.flatMap((view) =>
  TAKES.flatMap(([name, take, words, sandbox]) => [
    () => look(view, name, take, sandbox),
    ...(view.name === "laptop-dark" || view.name === "desktop-dark" ? [] : [() => look(view, name, empty(name, words))]),
  ]),
);
// Three browsers at a time.
await Promise.all([0, 1, 2].map(async () => {
  for (let job = jobs.shift(); job; job = jobs.shift()) await job();
}));
