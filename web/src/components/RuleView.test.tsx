// The rules screen words nothing about a rule itself: what it does, what it
// may be, how it reads and when it takes effect are the API's sentences.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import type { Rule } from "@/lib/api";
import { aBook, aRule, aRuleChange } from "@/lib/fixtures";
import { typedOf } from "@/lib/rules";
import { ChangeList } from "./ChangeList";
import { RuleForm } from "./RuleForm";
import { RuleList } from "./RuleList";

const words = (markup: string) => markup.replace(/<[^>]+>/g, "|").replace(/\|+/g, "|").replaceAll("&#x27;", "'");
const show = (rule: Rule, extra: Partial<Parameters<typeof RuleForm>[0]> = {}) =>
  renderToStaticMarkup(
    <RuleForm rule={rule} typed={typedOf(rule.value)} onType={() => {}} onSave={() => {}} onPutBack={() => {}} busy={null} saved={false} refused={null} search={null} {...extra} />,
  );

test.each(aBook().rules)("$name says what it may be and when it takes effect, in the API's words", (rule) => {
  const text = words(show(rule));
  expect(text).toContain(`|${rule.may_be}.|`);
  expect(text).toContain(`|${rule.takes_effect}|`);
});

test("one filled button, and the original only where there is one to put back", () => {
  const changed = show(aRule("wave_sizes"));
  expect(changed.match(/bg-accent /g)).toHaveLength(1);
  expect(words(changed)).toContain("|Put back the original|");
  expect(words(show(aRule("wave_wait")))).not.toContain("Put back");
});

test("a wave has one ring for each caregiver it asks, as typed", () => {
  const rings = (typed: string[]) => show(aRule("wave_sizes"), { typed }).split("border-marigold").length - 1;
  expect(rings(["4", "6", "10"])).toBe(20);
  expect(rings(["2"])).toBe(2);
  expect(rings(["", "9000"])).toBe(0); // nothing sensible to draw
});

test("a refusal is whole, is tied to its field, and is not said twice", () => {
  const rule = aRule("wave_wait");
  const clash = "Wave sizes and wait between waves: 3 waves 20 minutes apart take 40 minutes, which must be less than the search time after a no-show, 30 minutes.";
  const markup = show(rule, { typed: "20", refused: { why: [clash], stale: false } });
  expect(words(markup)).toContain(`|${clash}|`);
  expect(markup.match(/role="alert"/g)).toHaveLength(1);
  expect(markup).toMatch(/<input[^>]*aria-invalid="true"/);
  expect(words(markup)).toContain(`|${rule.may_be}.|`);
  const range = show(rule, { typed: "1", refused: { why: [`${rule.title}: ${rule.may_be}.`], stale: false } });
  expect(range.split(rule.may_be)).toHaveLength(2);
});

// Seen in a screenshot: the line drew a 45-minute search, beside a refusal
// about the 30-minute one.
test("a search is not drawn beside a refusal", () => {
  const rule = aRule("wave_wait");
  expect(words(show(rule, { search: [0, 22, 44] }))).toContain("How a search runs");
  expect(words(show(rule, { search: [0, 44, 89], refused: { why: ["No."], stale: false } }))).not.toContain("How a search runs");
});

test("when the rules moved on, the rule now is shown and what was typed is kept", () => {
  const why = "The rules have changed since you looked. Nothing was saved: look at them again, then make your change.";
  const markup = show(aRule("wave_wait"), { typed: "12", refused: { why: [why], stale: true } });
  expect(words(markup)).toContain(`|${why}|`);
  expect(words(markup)).toContain("The rule now: 10 minutes. What you typed is still below.");
  expect(markup).toMatch(/<input[^>]*value="12"/);
});

test("hours are the API's words, and with no list the rule is only shown", () => {
  const offered = [...show(aRule("quiet_hours")).matchAll(/<option[^>]*>([^<]+)</g)].map((found) => found[1]);
  expect(offered).toEqual(["7 pm", "8 pm", "9 pm", "10 pm", "11 pm", "4 am", "5 am", "6 am", "7 am"]);
  const shown = show(aRule("office_hours"));
  expect(shown).not.toMatch(/<select|<input|Save this rule/);
  expect(words(shown)).toContain("|9 am to 7 pm|");
});

test("no limit is a choice, and never a blank field", () => {
  const none = show(aRule("offer_limit"));
  expect(none.match(/type="radio"/g)).toHaveLength(2);
  expect(none).not.toContain('inputMode="numeric"');
  expect(words(show(aRule("offer_limit", { value: 4 })))).toContain("|Offers|");
  expect(show(aRule("offer_limit"), { typed: "4" })).toContain('inputMode="numeric"');
  expect(words(show(aRule("family_approval"), { typed: "20" }))).toContain("|minutes|");
});

test("a price taken off says so, and can be put on again", () => {
  const text = words(show(aRule("rate_card")));
  expect(text).toContain("|24 hours|No line|");
  expect(text).toContain("|Add this line|");
  expect(text.match(/Take this line off/g)).toHaveLength(2);
});

test("an area is a switch with its own name", () => {
  const markup = show(aRule("areas"));
  expect(markup.match(/role="switch"/g)).toHaveLength(2);
  expect(markup.match(/ checked=""/g)).toHaveLength(1);
});

test("the list says how each rule reads and which are changed or not saved", () => {
  const list = (drafts = {}) => words(renderToStaticMarkup(<RuleList book={aBook()} drafts={drafts} open="wave_wait" onPick={() => {}} problem={null} onRetry={() => {}} />));
  expect(list()).toContain("|Wave sizes|Changed|4, then 6, then 10|");
  expect(list()).toContain("|Wait between waves|10 minutes|");
  expect(list({ wave_wait: { typed: "12", version: 3 } })).toContain("|Wait between waves|Not saved|10 minutes|");
});

test("the history says what each rule was and is, and an empty one says why", () => {
  const history = (changes: Parameters<typeof ChangeList>[0]["changes"]) =>
    words(renderToStaticMarkup(<ChangeList changes={changes} rules={aBook().rules} problem={null} />));
  expect(history([aRuleChange()])).toContain("|Quiet hours|Was: 10 pm to 6 am|Now: 9 pm to 6 am|");
  // Seen in a screenshot: two rules changed at once came in the other order.
  const { quiet_hours } = aRuleChange().changes;
  const both = history([aRuleChange({ changes: { rate_card: quiet_hours, quiet_hours } })]);
  expect(both.indexOf("|Quiet hours|")).toBeLessThan(both.indexOf("|Rate card|"));
  expect(history([])).toContain("No rule has been changed yet.");
});
