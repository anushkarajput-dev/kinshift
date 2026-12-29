// The rules screen's own thinking (spec 013). It knows how each rule is laid
// out as a form, and which version of the rules a change was typed against.
// It does not know what a rule may be: whatever was typed is sent, and the API
// answers in a sentence when it is not allowed.

import type { Rule, RuleValue } from "./api";

/** A rule's value while it is being changed: every number is what was typed. */
export type Typed = string | null | string[] | Record<string, string | boolean | null>;

/** A change not saved yet, and the version of the rules it was typed against. */
export type Draft = { typed: Typed; version: number };
export type Drafts = Record<string, Draft>;

export type Kind = "waves" | "minutes" | "hours" | "limit" | "rates" | "areas" | "shown";

const KINDS: Record<string, Kind> = {
  wave_sizes: "waves",
  wave_wait: "minutes",
  search_time: "minutes",
  no_show_search_time: "minutes",
  quiet_hours: "hours",
  offer_limit: "limit",
  rate_card: "rates",
  office_hours: "hours",
  areas: "areas",
  family_approval: "limit",
};

/** How a rule is changed. One this page has never heard of, or an hour with no
 *  list of hours to pick from, is shown and cannot be changed here. */
export function kindOf(rule: Rule): Kind {
  const kind = KINDS[rule.name] ?? "shown";
  return kind === "hours" && !rule.choices ? "shown" : kind;
}

const FRONT_DESK = new Set(["rate_card", "office_hours", "areas"]);

/** The rules in the two groups the list shows them in, in the API's order. */
export const groupsOf = (rules: Rule[]): [title: string, rules: Rule[]][] => [
  ["Finding a caregiver", rules.filter((rule) => !FRONT_DESK.has(rule.name))],
  ["The front desk", rules.filter((rule) => FRONT_DESK.has(rule.name))],
];

type Part = string | number | boolean | null;
const partsOf = <T extends Part>(value: Record<string, Part>, turn: (part: Part) => T) =>
  Object.fromEntries(Object.entries(value).map(([part, one]) => [part, turn(one)]));

/** A saved value, as the form starts with it. */
export function typedOf(value: RuleValue): Typed {
  const turn = (part: Part) => (typeof part === "number" ? String(part) : part);
  if (Array.isArray(value)) return value.map(String);
  if (value !== null && typeof value === "object") return partsOf(value, turn) as Typed;
  return turn(value) as Typed;
}

const WHOLE = /^\d+$|^\d{1,3}(?:,\d{2,3})*,\d{3}$/;

/** What is sent for what was typed: a whole number as a number, and anything
 *  else exactly as it was typed, for the API to refuse. */
export function toSend(typed: Typed): unknown {
  const turn = (part: Part) =>
    typeof part === "string" && WHOLE.test(part.trim()) ? Number(part.trim().replaceAll(",", "")) : part;
  if (Array.isArray(typed)) return typed.map(turn);
  if (typed !== null && typeof typed === "object") return partsOf(typed, turn);
  return turn(typed);
}

const same = (one: unknown, other: unknown) => JSON.stringify(one) === JSON.stringify(other);

export const isUnsaved = (rule: Rule, draft?: Draft): boolean => draft !== undefined && !same(toSend(draft.typed), rule.value);
export const isChanged = (rule: Rule): boolean => !same(rule.value, rule.unchanged);

/** The quiet word at the end of a rule's row. */
export const markOf = (rule: Rule, draft?: Draft): string | null =>
  isUnsaved(rule, draft) ? "Not saved" : isChanged(rule) ? "Changed" : null;

const without = (drafts: Drafts, name: string): Drafts => Object.fromEntries(Object.entries(drafts).filter(([other]) => other !== name));

/** The drafts after something was typed. A draft keeps the version it was
 *  started from, and is gone once the rule is typed back to what it is. */
export function edited(drafts: Drafts, rule: Rule, typed: Typed, version: number): Drafts {
  const draft = { typed, version: drafts[rule.name]?.version ?? version };
  return isUnsaved(rule, draft) ? { ...drafts, [rule.name]: draft } : without(drafts, rule.name);
}

/** The drafts after a save. The saved one is gone, unless more was typed while
 *  it was on its way. The others typed against the same rules follow to the
 *  new version, because this page made the change. One typed against older
 *  rules does not: the API must be the one to say those have moved on. */
export function afterSave(drafts: Drafts, name: string, typed: Typed, version: { sent: number; now: number }): Drafts {
  const left = drafts[name] && same(drafts[name].typed, typed) ? without(drafts, name) : drafts;
  return Object.fromEntries(
    Object.entries(left).map(([other, draft]) => [other, draft.version === version.sent ? { ...draft, version: version.now } : draft]),
  );
}

/** One draft, once its owner has been shown the rules as they are now. */
export const broughtForward = (drafts: Drafts, name: string, version: number): Drafts =>
  drafts[name] ? { ...drafts, [name]: { ...drafts[name], version } } : drafts;

const SEARCH = ["wave_sizes", "wave_wait", "search_time", "no_show_search_time"];

/** Where on a search's line each wave is asked, from 0 at its start to 100
 *  where it is given up. What is typed is drawn as soon as it can be; until
 *  then, the rules as saved. Null beside a rule that is not about a search. */
export function searchOf(rules: Rule[], name: string, drafts: Drafts): number[] | null {
  if (!SEARCH.includes(name)) return null;
  const draw = (typed: Drafts) => {
    const read = (which: string) => {
      const rule = rules.find((one) => one.name === which);
      return typed[which] ? toSend(typed[which].typed) : rule?.value;
    };
    const [waves, wait, length] = [read("wave_sizes"), read("wave_wait"), read(name === "no_show_search_time" ? name : "search_time")];
    if (!Array.isArray(waves) || !waves.length || typeof wait !== "number" || typeof length !== "number") return null;
    const at = waves.map((_, wave) => ((wave * wait) / length) * 100);
    return at.every((place) => place < 100) ? at : null;
  };
  return draw(drafts) ?? draw({});
}
