// The care screen shows what was written and gives it no weight of its own.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { aReport, aWeek } from "@/lib/fixtures";
import { ReportList } from "./ReportList";
import { ReportView } from "./ReportView";
import { WeeklyList } from "./WeeklyList";

const words = (markup: string) => markup.replace(/<[^>]+>/g, "|").replace(/\|+/g, "|");
const COLOURS = /text-(success|danger|warning)|bg-(success|danger|warning)/;
const list = (state: string) =>
  renderToStaticMarkup(<ReportList reports={[aReport(state)]} selected={null} onPick={() => {}} problem={null} empty={null} />);

test("a problem is whole, comes before the questions, and has no colour", () => {
  const markup = renderToStaticMarkup(<ReportView found={aReport("problem")} />);
  const text = words(markup);
  const said = text.indexOf("Dopahar ko unhe chakkar aaya tha aur khana nahi khaya");
  expect(said).toBeGreaterThan(-1);
  expect(said).toBeLessThan(text.indexOf("usual?"));
  expect(markup).not.toMatch(COLOURS);
  expect(markup).not.toContain("<svg");
});

test("a report passed on looks like any other in the list", () => {
  expect(list("problem")).not.toMatch(COLOURS);
  expect(list("problem").replace("Passed to you", "Report finished")).toBe(list("finished"));
});

test("one visit is not counted, and more than one is", () => {
  expect(words(list("finished"))).not.toContain("newest first");
  const two = [aReport("finished"), aReport("open", { id: "r2" })];
  expect(words(renderToStaticMarkup(<ReportList reports={two} selected={null} onPick={() => {}} problem={null} empty={null} />))).toContain("2, newest first");
});

test("a problem links to its own case, and the page offers no action on it", () => {
  const markup = renderToStaticMarkup(<ReportView found={aReport("problem")} />);
  expect(markup).toMatch(/href="\/console#case=c1"/);
  expect(markup).not.toContain("<button");
  expect(renderToStaticMarkup(<ReportView found={aReport("finished")} />)).not.toContain("/console");
});

test("what the family was told is the API's sentence", () => {
  expect(words(renderToStaticMarkup(<ReportView found={aReport("finished")} />))).toContain("|Rekha S. was with Mr Chopra.|");
});

test("a family's complaint is whole, in the API's words, with a way to its case", () => {
  const weeks = [aWeek("problem", "A problem or a complaint, to the owner", { said: ["Didi kal der se aayi thi"], case_id: "c9" }), aWeek("not_asked", "Not asked this week: it is quiet hours", { id: "w2", family: null })];
  const markup = renderToStaticMarkup(<WeeklyList weeks={weeks} problem={null} />);
  expect(words(markup)).toContain("|Didi kal der se aayi thi|");
  expect(words(markup)).toContain("|Not asked this week: it is quiet hours|");
  expect(markup.match(/href="\/console#case=c9"/g)).toHaveLength(1);
  expect(markup).not.toMatch(COLOURS);
});
