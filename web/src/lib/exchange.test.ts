// "How a shift gets refilled" on the landing page. The people are invented; the
// sentences must be the system's own, so they are read from its templates.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { LANES, LAST, MOMENTS, SAID, STEPS } from "./exchange";

const TEMPLATES = readFileSync(join(__dirname, "../../../src/kinshift/templates.py"), "utf8");
const WHEN = "24 Dec, 8:00 am";
const BLANKS = { when: WHEN, type: "day", client: "Mrs Gupta", area: "DLF Phase 2", caregiver: "Umesh Z." };

function template(key: string, language: string, name: string): string {
  const block = TEMPLATES.slice(TEMPLATES.indexOf(`\n    "${key}": {`));
  const [, quoted] = new RegExp(`"${language}": ((?:\\s*"[^"]*")+)`).exec(block) ?? [];
  const words = [...quoted.matchAll(/"([^"]*)"/g)].map((m) => m[1]).join("");
  return words.replace(/\{(\w+)\}/g, (_, blank: string) => ({ ...BLANKS, name })[blank] ?? "?");
}

describe("what Kinshift says is what it would really send", () => {
  const sent = SAID.filter((one) => one.template);
  test("every message from Kinshift names its template", () => {
    expect(sent).toHaveLength(SAID.filter((one) => one.from === "kinshift").length);
    expect(sent.length).toBeGreaterThan(6);
  });
  test.each(sent.map((one) => [one.lane, one.template, one] as const))("to %s: %s", (lane, key, one) => {
    const { name, language } = LANES.find((person) => person.id === lane)!;
    expect(one.text).toBe(template(key!, language, name));
  });
});

describe("the order of it", () => {
  test("nobody is told anything before a caregiver has written", () => {
    expect(SAID.filter((one) => one.at === 1).map((one) => one.from)).toEqual(["them"]);
    expect(SAID.some((one) => one.at === 0)).toBe(false);
  });
  test("two people say yes at the same moment, and one is confirmed", () => {
    const yes = SAID.filter((one) => one.from === "them" && one.at > 1);
    expect(new Set(yes.map((one) => one.at)).size).toBe(1);
    expect(yes).toHaveLength(2);
    expect(SAID.filter((one) => one.template === "confirmed")).toHaveLength(1);
  });
  test("every moment is in a step, and every message in a moment", () => {
    expect(MOMENTS).toHaveLength(LAST + 1);
    for (const one of SAID) expect(MOMENTS[one.at]).toBeDefined();
    for (const moment of MOMENTS) expect(moment.step).toBeLessThan(STEPS.length);
  });
});
