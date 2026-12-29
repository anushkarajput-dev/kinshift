// Seen in the console: the link to the other screen was underlined in the
// accent colour and the screen you were on was plain, so it read backwards.
// Now a segmented control: the raised tab is the screen you are on.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { AppBar, Screens } from "./AppBar";

const tag = (markup: string, pattern: RegExp) => pattern.exec(markup)?.[0] ?? "";

const ALL = ["sandbox", "console", "enquiries", "applicants", "care"] as const;

test.each(ALL)("on the %s screen, that screen is the one marked", (on) => {
  const markup = renderToStaticMarkup(<Screens on={on} />);
  const here = tag(markup, /<span[^>]*aria-current="page"[^>]*>.*?bg-thumb/);
  expect(here).toContain("font-semibold");
  expect(markup.split("bg-thumb")).toHaveLength(2); // one raised tab
  expect(markup.split('aria-current="page"')).toHaveLength(2); // exactly one "you are here"
  for (const other of ALL.filter((one) => one !== on)) {
    const link = tag(markup, new RegExp(`<a[^>]*href="/${other}"[^>]*>`));
    expect(link).not.toBe("");
    expect(link.split(/[\s"]/)).not.toContain("underline");
    expect(link).toContain("text-muted");
  }
});

test("the five screens are named in one order everywhere", () => {
  const names = (on: (typeof ALL)[number]) =>
    renderToStaticMarkup(<Screens on={on} />).replace(/<[^>]+>/g, "|").split("|").filter(Boolean);
  expect(names("sandbox")).toEqual(["Sandbox", "Console", "Enquiries", "Applicants", "Care"]);
  for (const on of ALL) expect(names(on)).toEqual(names("sandbox"));
});

// The rules belong to the agency, not to the day's work: they are reached from
// beside its name, and with them open no tab is raised.
test("the rules are beside the agency's name, and marked only when open", () => {
  const me = { tenant_id: "t", agency: "Demo Home Care", now: "2026-01-07T14:44:00+00:00", speed: 60, expires_at: null } as never;
  const away = renderToStaticMarkup(<AppBar on="care" me={me} now={null} />);
  expect(away).toMatch(/<a[^>]*href="\/rules"/);
  expect(away.split('aria-current="page"')).toHaveLength(2);
  const here = renderToStaticMarkup(<AppBar on="rules" me={me} now={null} />);
  expect(here).not.toContain('href="/rules"');
  expect(here.split('aria-current="page"')).toHaveLength(2);
  expect(here.split("bg-thumb")).toHaveLength(2);
  expect(here).toMatch(/aria-current="page"[^>]*>.*Rules/);
});
