// The rules screen's own thinking: what was typed, what is sent, and which
// version it was typed against. What a rule may be is the API's to judge.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { aBook, aRule } from "./fixtures";
import { afterSave, broughtForward, edited, groupsOf, kindOf, markOf, searchOf, toSend, typedOf } from "./rules";

const RULEBOOK = readFileSync(join(__dirname, "../../../src/kinshift/rulebook.py"), "utf8");
const NAMES = [.../NAMES = \(([\s\S]*?)\)/.exec(RULEBOOK)![1].matchAll(/"(\w+)"/g)].map((found) => found[1]);

describe("every rule the backend has can be changed here", () => {
  test("the search finds them", () => expect(NAMES.length).toBeGreaterThanOrEqual(9));
  test.each(NAMES)("%s", (name) => {
    expect(kindOf(aRule(name, { choices: {} }))).not.toBe("shown"); // hours need the API's list, below
    expect(aBook().rules.some((rule) => rule.name === name)).toBe(true);
  });
});

test("a rule nobody has told this page about is only shown", () => {
  expect(kindOf({ ...aRule("wave_wait"), name: "something_new" })).toBe("shown");
});

test("hours are offered only from the API's own list", () => {
  expect(kindOf(aRule("quiet_hours"))).toBe("hours");
  expect(kindOf(aRule("office_hours"))).toBe("shown"); // no list came with it
});

test("every rule is in one group, in the API's order", () => {
  const groups = groupsOf(aBook().rules);
  expect(groups.map(([title]) => title)).toEqual(["Finding a caregiver", "The front desk"]);
  expect(groups[1][1].map((rule) => rule.name)).toEqual(["rate_card", "office_hours", "areas"]);
  expect(groups.flatMap(([, rules]) => rules)).toHaveLength(aBook().rules.length);
});

describe("what was typed", () => {
  test.each(aBook().rules)("$name comes back as it was, untouched", (rule) => {
    expect(toSend(typedOf(rule.value))).toEqual(rule.value);
  });

  test("what is not a whole number is sent as it was typed, for the API to refuse", () => {
    expect(toSend(["3", "", "ten", "2.5", "-1"])).toEqual([3, "", "ten", "2.5", "-1"]);
  });

  // The hint under the rate card says "20,000", so an amount may be typed so.
  test("a comma between thousands is read, and any other is not", () => {
    expect(["1,100", "1,00,000", "1,5", "12,", " 40 "].map(toSend)).toEqual([1100, 100000, "1,5", "12,", 40]);
  });
});

describe("a change not saved yet", () => {
  const wait = aRule("wave_wait");

  test("is marked, before a change that was saved", () => {
    expect(markOf(wait)).toBeNull();
    expect(markOf(aRule("wave_sizes"))).toBe("Changed");
    expect(markOf(aRule("wave_sizes"), { typed: ["4", "6"], version: 3 })).toBe("Not saved");
  });

  test("remembers the version it was started from", () => {
    const first = edited({}, wait, "12", 3);
    expect(edited(first, wait, "13", 4)).toEqual({ wave_wait: { typed: "13", version: 3 } });
  });

  test("is gone when the rule is typed back to what it is", () => {
    expect(edited(edited({}, wait, "12", 3), wait, "10", 3)).toEqual({});
  });

  test("of another rule survives a save, and follows it to the new version", () => {
    const drafts = { wave_wait: { typed: "12", version: 3 }, search_time: { typed: "50", version: 3 } };
    expect(afterSave(drafts, "wave_wait", "12", { sent: 3, now: 4 })).toEqual({ search_time: { typed: "50", version: 4 } });
  });

  // It was typed against rules that somebody else has changed since, so the
  // API must be the one to say so.
  test("typed against older rules is not made to look new by a save", () => {
    const drafts = { wave_wait: { typed: "12", version: 3 }, search_time: { typed: "50", version: 2 } };
    expect(afterSave(drafts, "wave_wait", "12", { sent: 3, now: 4 })).toEqual({ search_time: { typed: "50", version: 2 } });
  });

  test("typed while the save was on its way is kept", () => {
    expect(afterSave({ wave_wait: { typed: "15", version: 3 } }, "wave_wait", "12", { sent: 3, now: 4 })).toEqual({ wave_wait: { typed: "15", version: 4 } });
  });

  test("refused as out of date keeps what was typed, beside the rules as they are now", () => {
    expect(broughtForward({ wave_wait: { typed: "12", version: 3 } }, "wave_wait", 5)).toEqual({ wave_wait: { typed: "12", version: 5 } });
  });
});

describe("the picture of a search", () => {
  const { rules } = aBook();
  const at = (drafts: Parameters<typeof searchOf>[2] = {}, name = "wave_wait") => searchOf(rules, name, drafts)?.map(Math.round);

  test("puts each wave where its wait puts it", () => {
    expect(at()).toEqual([0, 22, 44]); // 0, 10 and 20 of 45 minutes
    expect(at({}, "no_show_search_time")).toEqual([0, 33, 67]); // of 30
  });

  test("follows what is typed as soon as it can be drawn", () => {
    expect(at({ wave_wait: { typed: "15", version: 3 } })).toEqual([0, 33, 67]);
    expect(at({ wave_sizes: { typed: ["4", "6"], version: 3 } })).toEqual([0, 22]);
    expect(at({ wave_wait: { typed: "", version: 3 } })).toEqual([0, 22, 44]);
    expect(at({ wave_wait: { typed: "500", version: 3 } })).toEqual([0, 22, 44]);
  });

  test("is only beside the rules it is about", () => {
    expect(searchOf(rules, "rate_card", {})).toBeNull();
  });
});
