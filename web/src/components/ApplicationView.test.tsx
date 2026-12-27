// What the applicants screen may never do: add marks up, colour them, or show
// one without saying how it was made.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, test } from "vitest";
import type { ApplicationInFull } from "@/lib/api";
import { anApplication } from "@/lib/fixtures";
import { ApplicationList } from "./ApplicationList";
import { ApplicationView } from "./ApplicationView";

const view = (found: ApplicationInFull) =>
  renderToStaticMarkup(<ApplicationView found={found} busy={null} problem={null} onAct={() => {}} />);
const words = (markup: string) => markup.replace(/<[^>]+>/g, "|").replace(/\|+/g, "|");
const COLOURS = /text-(success|danger|warning)|bg-(success|danger|warning)/;

describe("marks", () => {
  test("no count of what was found is anywhere on the page or in the list", () => {
    const list = renderToStaticMarkup(
      <ApplicationList title="Ready for you" applications={[anApplication("ready")]} selected="a1" onPick={() => {}} />);
    for (const markup of [view(anApplication("ready")), list]) expect(words(markup)).not.toMatch(/\d+ of \d+ found|%|score|rank/i);
  });

  test("found and not found look the same: no colour, and the same classes", () => {
    const markup = view(anApplication("ready"));
    expect(markup).not.toMatch(COLOURS);
    const classOf = (label: string) => new RegExp(`class="([^"]*)"[^>]*>${label}<`).exec(markup)?.[1];
    expect(classOf("Found")).toBeTruthy();
    expect(classOf("Found")).toBe(classOf("No words found"));
  });

  test("how they were made is said above them, not after", () => {
    const text = words(view(anApplication("ready")));
    const said = text.indexOf("Checked by keyword matching. Keyword matching looks for words.");
    expect(said).toBeGreaterThan(-1);
    expect(said).toBeLessThan(text.indexOf("Says they would check"));
  });

  test("with no marks there is no checklist, only the API's reason", () => {
    const text = words(view(anApplication("interviewing")));
    expect(text).not.toContain("The agency’s checklist");
    expect(text).toContain("The interview is not finished");
  });

  test("a question nobody answered has no checklist under it", () => {
    const ready = anApplication("ready");
    const questions = ready.questions.map((one) => one.question !== "situation_1" ? one : {
      ...one, state: "not_answered", said: "Not answered", times_asked: 2, messages: [],
      checklist: one.checklist.map((item) => ({ ...item, mark: "no_answer", mark_label: "No answer", quote: null })),
    });
    const markup = view({ ...ready, questions });
    const text = words(markup);
    expect(markup.replace(/<[^>]+>/g, "")).toContain("Not answered, after being asked twice.");
    expect(text).not.toContain("|No answer|");
    expect(text.split("The agency’s checklist")).toHaveLength(2); // the other one's
  });

  test("only a quote can be pressed: there is nothing to light for the others", () => {
    const markup = view(anApplication("ready"));
    expect(markup.match(/aria-pressed/g)).toHaveLength(1);
  });
});

describe("the owner decides", () => {
  test("neither button is the filled one, so the page recommends neither", () => {
    const markup = view(anApplication("ready"));
    expect(words(markup)).toContain("|Shortlist|");
    expect(markup).not.toMatch(/<button[^>]*bg-accent/);
  });

  test("a closed application offers nothing", () => {
    expect(view(anApplication("closed"))).not.toContain("data-action");
  });

  test("a refusal is shown as the API said it", () => {
    const markup = renderToStaticMarkup(
      <ApplicationView found={anApplication("ready")} busy={null} problem="This application is already closed." onAct={() => {}} />);
    expect(markup).toMatch(/role="alert"[^>]*>This application is already closed\./);
  });
});

test("a long unbroken word and markup in a message are shown as written", () => {
  const body = `<b>${"averyverylongword".repeat(12)}</b>`;
  const ready = anApplication("ready");
  const questions = ready.questions.map((one) => (one.question === "situation_2" ? { ...one, messages: [{ id: 40, body, at: ready.opened_at }] } : one));
  const markup = view({ ...ready, questions });
  expect(markup).toContain("&lt;b&gt;averyvery");
  expect(markup).toContain("wrap-anywhere");
});
