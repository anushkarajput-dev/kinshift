// The words of the applicants screen, and the rule that it offers exactly the
// actions the API lists. Nothing here may add marks up, rank or sort.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import {
  applicationActionsOf, applicationFactsOf, applicationHintOf, askingOf, cut, knownApplicationActions, linedUp, lineOf,
  situationsOf, whenListed,
} from "./applications";
import { anApplication } from "./fixtures";

const python = (file: string) => readFileSync(join(__dirname, "../../../src/kinshift", file), "utf8");

describe("the list", () => {
  const list = [
    anApplication("interviewing", { id: "a5" }), anApplication("ready", { id: "a4" }), anApplication("closed", { id: "a3" }),
    anApplication("ready", { id: "a2" }), anApplication("shortlisted", { id: "a1" }),
  ];
  const ids = (groups: ReturnType<typeof linedUp>["waiting"]) => groups.map(({ title, applications }) => [title, applications.map(({ id }) => id)]);

  test("is grouped by stage only, and keeps the API's order inside a stage", () => {
    const { waiting, over } = linedUp(list);
    expect(ids(waiting)).toEqual([["Ready for you", ["a4", "a2"]], ["Interviewing", ["a5"]]]);
    expect(ids(over)).toEqual([["Shortlisted", ["a1"]], ["Closed", ["a3"]]]);
  });

  test("a stage nobody is in has no heading", () => {
    expect(ids(linedUp([list[0]]).waiting)).toEqual([["Interviewing", ["a5"]]]);
    expect(linedUp([list[0]]).over).toEqual([]);
  });

  test("a stage this page has never heard of is still listed, under the API's own words", () => {
    expect(ids(linedUp([anApplication("visiting")]).waiting)).toEqual([["Somewhere new", ["a1"]]]);
  });

  test("the order is the same whatever the marks say", () => {
    const none = list.map((one) => ({ ...one, questions: one.questions.map((q) => ({ ...q, checklist: [], found: null })) }));
    expect(ids(linedUp(none).waiting)).toEqual(ids(linedUp(list).waiting));
  });

  test("a row says what is known, and never that something was not answered", () => {
    expect(lineOf(anApplication("ready"))).toBe("5 years, Caring for someone who is bedridden, Sector 45");
    const facts = anApplication("ready").facts.map((fact, index) => (index ? fact : { ...fact, state: "not_answered", said: "Not answered" }));
    expect(lineOf(anApplication("ready", { facts }))).not.toContain("Not answered");
    expect(lineOf(anApplication("interviewing", { facts: [] }))).toBe("Nothing known yet");
  });

  test("while the interview runs a row says how far it is; after it, the day it finished", () => {
    expect(whenListed(anApplication("interviewing"))).toBe("2 of 7 answered");
    expect(whenListed(anApplication("ready"))).toBe("Mon 5 Jan");
  });
});

describe("the facts", () => {
  test("are the API's own words, and one being asked for says so", () => {
    expect(applicationFactsOf(anApplication("interviewing")).map(({ label, value, missing }) => [label, value, missing])).toEqual([
      ["Experience", "5 years", false],
      ["Skills", "Caring for someone who is bedridden", false],
      ["Areas", "Being asked now", true],
      ["Shift types", "Not asked yet", true],
      ["Expected pay", "Not asked yet", true],
    ]);
  });

  test("“yet” is a promise: an interview the owner ended makes none", () => {
    const facts = anApplication("interviewing").facts;
    const said = applicationFactsOf(anApplication("closed", { facts, asked: null, finished_at: null })).map(({ value }) => value);
    expect(said.slice(2)).toEqual(["Not asked", "Not asked", "Not asked"]);
  });
});

describe("the two situations", () => {
  test("only the two are shown with their words, in the API's order", () => {
    expect(situationsOf(anApplication("ready")).map(({ label }) => label)).toEqual(["First situation", "Second situation"]);
  });

  test("a question never answered says how often it was asked", () => {
    const [first] = situationsOf(anApplication("ready"));
    expect(askingOf({ ...first, state: "not_answered", said: "Not answered", times_asked: 2, messages: [] }, true)).toBe("Not answered, after being asked twice.");
    expect(askingOf({ ...first, state: "not_answered", said: "Not answered", times_asked: 1, messages: [] }, true)).toBe("Not answered.");
    expect(askingOf({ ...first, state: "asked", messages: [] }, true)).toBe("Being asked now");
    expect(askingOf({ ...first, state: "waiting", messages: [] }, true)).toBe("Not asked yet");
    expect(askingOf({ ...first, state: "waiting", messages: [] }, false)).toBe("Not asked");
    expect(askingOf(first, true)).toBeNull();
  });
});

describe("a quote is lit where the API says it is", () => {
  test("the three parts put together are the message, letter for letter", () => {
    const body = "Mera Aadhaar [number] hai. Unhe hilaungi nahi";
    const parts = cut(body, 27, 45);
    expect(parts).toEqual(["Mera Aadhaar [number] hai. ", "Unhe hilaungi nahi", ""]);
    expect(parts.join("")).toBe(body);
  });

  // Python counts an emoji as one character and a browser counts it as two.
  test("an emoji before the quote does not move it", () => {
    expect(cut("🙏 Doctor ko call karungi", 2, 25)).toEqual(["🙏 ", "Doctor ko call karungi", ""]);
  });

  test("Hindi is cut where Python cut it", () => {
    const body = "पहले चोट देखूँगी, फिर डॉक्टर";
    const start = Array.from("पहले ").length;
    const end = start + Array.from("चोट देखूँगी").length;
    expect(cut(body, start, end)[1]).toBe("चोट देखूँगी");
  });
});

describe("exactly the actions the API lists", () => {
  /** Every action `owner.allowed_for_application` can return. */
  const rule = /^def allowed_for_application[\s\S]*?(?=^def )/m.exec(python("owner.py"))?.[0] ?? "";
  const listed = [...new Set([...rule.matchAll(/\["?([^\]]*)\]/g)].flatMap(([group]) => [...group.matchAll(/"([a-z_]+)"/g)].map((m) => m[1])))].sort();

  test("the rule in owner.py really was read, and each action has words", () => {
    expect(listed).toEqual(["check_again", "close", "shortlist"]);
    expect([...knownApplicationActions].sort()).toEqual(listed);
  });

  test("in the API's order, and one with no words is left out", () => {
    expect(applicationActionsOf(anApplication("ready")).map(({ label }) => label)).toEqual(["Shortlist", "Close"]);
    expect(applicationActionsOf(anApplication("ready", { actions: ["promote", "close"] })).map(({ action }) => action)).toEqual(["close"]);
    expect(applicationActionsOf(anApplication("closed"))).toEqual([]);
  });

  test("closing asks first, and so does shortlisting somebody still being interviewed", () => {
    const asks = (stage: string) => Object.fromEntries(applicationActionsOf(anApplication(stage)).map(({ action, question }) => [action, question?.title ?? null]));
    expect(asks("ready")).toEqual({ shortlist: null, close: "Close this application?" });
    expect(asks("interviewing")).toEqual({ shortlist: "Shortlist before the interview is finished?", close: "Close this application?" });
  });

  test("the hint says nobody is told, and is silent once nothing can be done", () => {
    expect(applicationHintOf(anApplication("ready"))).toBe("Neither sends Applicant 1 anything. You tell them yourself, in the chat or by calling.");
    expect(applicationHintOf(anApplication("shortlisted"))).toBe("Closing does not send Applicant 1 anything. You tell them yourself, in the chat or by calling.");
    expect(applicationHintOf(anApplication("interviewing"))).toContain("Either one ends the interview");
    expect(applicationHintOf(anApplication("closed"))).toBeNull();
  });
});
