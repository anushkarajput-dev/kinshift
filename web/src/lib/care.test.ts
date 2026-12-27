// The words of the care screen. What a caregiver or a family wrote is shown
// whole; nothing here sums it up, sorts it or gives it a colour.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, test } from "vitest";
import { answerOf, caseLineOf, howOf, knownAnswers, knownReportStates, noteOfVisit, reportStateOf, saidIn, toldLineOf } from "./care";
import { aCase, aReport, aWeek } from "./fixtures";

const migration = readFileSync(join(__dirname, "../../../migrations/versions/0011_shift_reports.py"), "utf8");
const allowed = (column: string) =>
  [...(new RegExp(`${column} IN \\(([^)]*)\\)`).exec(migration)?.[1] ?? "").matchAll(/'([a-z_]+)'/g)].map((m) => m[1]);

describe("a report", () => {
  test("every state and answer the database can hold has words", () => {
    expect(allowed("state")).toHaveLength(3);
    expect([...knownReportStates].sort()).toEqual(allowed("state").sort());
    expect(allowed("answer")).toHaveLength(4);
    expect([...knownAnswers].sort()).toEqual(allowed("answer").sort());
  });

  test.each([["open", "Report still open"], ["finished", "Report finished"], ["problem", "Passed to you"], ["paused", "Report"]])(
    "%s is “%s”", (state, words) => expect(reportStateOf(aReport(state))).toBe(words));

  test("a question with no answer says why there is none", () => {
    const answers = (state: string) => aReport(state).questions.map((one) => answerOf(aReport(state), one));
    expect(answers("open")).toEqual([
      { words: "Yes", given: true }, { words: "Waiting", given: false }, { words: "Not asked yet", given: false }]);
    expect(answers("problem")).toEqual([
      { words: "In their own words", given: true }, { words: "Not asked", given: false }, { words: "Not asked", given: false }]);
    const asked = { key: "tasks", question: "?", answer: null, asked: 1, said: [] };
    expect(answerOf(aReport("problem"), asked).words).toBe("Not answered");
    expect(answerOf(aReport("finished"), { ...asked, answer: "not_answered" })).toEqual({ words: "Not answered", given: false });
  });
});

describe("what the caregiver wrote", () => {
  test("one message that answered three questions is shown once", () => {
    expect(saidIn(aReport("finished"))).toEqual(["Haan sab theek"]);
  });

  test("is whole, letter for letter, spaces and all", () => {
    const said = "  Dawai  nahi di!!\nStock khatam 😟 ";
    const report = aReport("problem", { questions: [{ key: "usual", question: "?", answer: "written", asked: 1, said: [said] }] });
    expect(saidIn(report)).toEqual([said]);
  });

  // After a problem the report asks nothing more, and what the caregiver
  // writes next is kept on the case. Leaving it out would show half of it.
  test("what they added to the case afterwards is there too, and a family's words are not", () => {
    const first = aReport("problem").questions[0].said[0];
    const notes = [
      { by: "p1", messages: [first] },
      { by: "p1", messages: ["Ab bukhar bhi hai"] },
      { by: "f1", messages: ["Papa kaise hain?"] },
    ];
    const report = aReport("problem", { case: { ...aCase("care", { notes }), family_line: null } });
    expect(saidIn(report)).toEqual([first, "Ab bukhar bhi hai"]);
  });
});

describe("the case and the family", () => {
  test("an open case waits on the console, and a closed one says how it ended", () => {
    expect(caseLineOf(aCase("care"))).toBe("Waiting for you on the console");
    expect(caseLineOf(aCase("care", { status: "closed", outcome: "Spoke to the family" }))).toBe("Spoke to the family");
  });

  test("the note is the API's sentence, or the API's reason, or not decided yet", () => {
    expect(noteOfVisit(aReport("finished"))).toEqual({ said: "Rekha S. was with Mr Chopra.", from: "Kinshift to Arjun, 8:10 pm" });
    expect(noteOfVisit(aReport("problem"))).toEqual({ line: "The note is held: a care case about this visit is open" });
    expect(noteOfVisit(aReport("open"))).toEqual({ line: "Nothing yet. The note is decided after the report." });
    expect(noteOfVisit(aReport("finished", { note: null }))).toEqual({ line: "Nothing yet." });
  });

  test("the coordinator's line to the family is told apart from the note", () => {
    const withLine = (line: { due_at: string | null; told_at: string | null } | null, status: "open" | "closed" = "open") =>
      toldLineOf(aReport("problem", { case: { ...aCase("care", { status }), family_line: line } }));
    // When it is due is not a promise: in quiet hours the backend moves it to
    // the morning, and it is not sent at all while the owner holds the chat.
    expect(withLine({ due_at: "2026-01-05T17:30:00+00:00", told_at: null })).toBeNull();
    expect(withLine({ due_at: null, told_at: "2026-01-05T17:30:00+00:00" })).toBe("Told at 11:00 pm that the coordinator will call them.");
    expect(withLine({ due_at: null, told_at: "2026-01-05T17:30:00+00:00" }, "closed")).not.toBeNull(); // it was still sent
    expect(withLine(null)).toBeNull();
    expect(toldLineOf(aReport("finished"))).toBeNull();
  });
});

test("a week is in the API's own words, and says when it was asked again", () => {
  expect(howOf(aWeek("fine", "Answered: fine"))).toBe("Answered: fine");
  expect(howOf(aWeek("open", "Asked, and not answered yet", { asked_twice: true }))).toBe("Asked, and not answered yet. Asked a second time");
});
