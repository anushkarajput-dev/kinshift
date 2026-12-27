// Seen in the console: the link to the other screen was underlined in the
// accent colour and the screen you were on was plain, so it read backwards.
// Now a segmented control: the raised tab is the screen you are on.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Screens } from "./AppBar";

const tag = (markup: string, pattern: RegExp) => pattern.exec(markup)?.[0] ?? "";

test.each([
  ["console", ["/sandbox", "/enquiries"]],
  ["sandbox", ["/console", "/enquiries"]],
  ["enquiries", ["/sandbox", "/console"]],
] as const)("on the %s screen, that screen is the one marked", (on, others) => {
  const markup = renderToStaticMarkup(<Screens on={on} />);
  const here = tag(markup, /<span[^>]*aria-current="page"[^>]*>.*?bg-thumb/);
  expect(here).toContain("font-semibold");
  expect(markup.split("bg-thumb")).toHaveLength(2); // one raised tab
  expect(markup.split('aria-current="page"')).toHaveLength(2); // exactly one "you are here"
  for (const other of others) {
    const link = tag(markup, new RegExp(`<a[^>]*href="${other}"[^>]*>`));
    expect(link).not.toBe("");
    expect(link.split(/[\s"]/)).not.toContain("underline");
    expect(link).toContain("text-muted");
  }
});

test("the three screens are named in one order everywhere", () => {
  const names = (on: "sandbox" | "console" | "enquiries") =>
    renderToStaticMarkup(<Screens on={on} />).replace(/<[^>]+>/g, "|").split("|").filter(Boolean);
  expect(names("sandbox")).toEqual(["Sandbox", "Owner’s console", "Enquiries"]);
  expect(names("enquiries")).toEqual(names("sandbox"));
});
