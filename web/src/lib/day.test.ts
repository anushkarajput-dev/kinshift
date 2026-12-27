// The day drawn across the top of the sandbox, from shifts shaped like the API's.
import { describe, expect, test } from "vitest";
import type { Shift } from "./api";
import { dayMarks, HOUR, layDay, nightsOf } from "./day";

// 8:00 pm on Monday 5 January, in India.
const NOW = "2026-01-05T14:30:00+00:00";
const inHours = (hours: number) => new Date(Date.parse(NOW) + hours * HOUR).toISOString();
const shift = (id: string, starts_at: string, status = "scheduled"): Shift => ({
  id, client: "Mrs Gupta", starts_at, status, caregiver: status === "searching" ? null : "Umesh Z.",
  open_offers: 0, reminded: false, escalation_reason: null,
});

describe("where the shifts are on the day", () => {
  test("one that has started is under way; one that has not is ahead", () => {
    const { underWay, ahead } = layDay([shift("a", inHours(-3)), shift("b", NOW), shift("c", inHours(2))], NOW);
    expect(underWay.map((s) => s.id)).toEqual(["a", "b"]);
    expect(ahead.map((g) => g.shifts.map((s) => s.id))).toEqual([["c"]]);
  });

  test("those that start together are one group, at their hour", () => {
    const { ahead } = layDay([shift("a", inHours(12)), shift("b", inHours(12)), shift("c", inHours(24))], NOW);
    expect(ahead.map((g) => [g.at, g.shifts.length])).toEqual([[inHours(12), 2], [inHours(24), 1]]);
    expect(ahead.every((g) => g.drawnAt === g.at)).toBe(true);
  });

  test("a group too close to the one before is drawn beside it, and keeps its true time", () => {
    const eight = Array.from({ length: 8 }, (_, n) => shift(`s${n}`, inHours(12)));
    const { ahead } = layDay([...eight, shift("late", inHours(13))], NOW);
    expect(ahead[1].at).toBe(inHours(13));
    expect(Date.parse(ahead[1].drawnAt)).toBeGreaterThan(Date.parse(inHours(13)));
  });

  test("the order the API sends does not matter, and an empty day is empty", () => {
    expect(layDay([shift("c", inHours(5)), shift("a", inHours(1))], NOW).ahead.map((g) => g.shifts[0].id)).toEqual(["a", "c"]);
    expect(layDay([], NOW)).toEqual({ underWay: [], ahead: [] });
  });
});

describe("the hours under it", () => {
  const marks = dayMarks(NOW);
  test("every second hour, on India's clock, from before now to past the last shift", () => {
    expect(marks.slice(0, 4).map((m) => m.label)).toEqual(["6 pm", "8 pm", "10 pm", "Tue"]);
    expect(Date.parse(marks[0].at)).toBeLessThan(Date.parse(NOW));
    expect(Date.parse(marks[marks.length - 1].at)).toBeGreaterThan(Date.parse(inHours(24)));
  });
  test("midnight is named for the day it begins", () => {
    expect(marks.filter((m) => m.midnight).map((m) => m.label)).toEqual(["Tue"]);
  });
  test("a mark is the same one a moment later, so it slides and is not redrawn", () => {
    const later = dayMarks(inHours(0.5)).map((m) => m.at);
    expect(marks.map((m) => m.at).filter((at) => later.includes(at)).length).toBeGreaterThan(10);
  });
});

test("night is from eight to six, and the one it is now is included", () => {
  const nights = nightsOf(NOW);
  expect(nights[0]).toEqual({ from: "2026-01-05T14:30:00.000Z", to: "2026-01-06T00:30:00.000Z" });
  expect(nightsOf("2026-01-05T20:00:00+00:00")[0].from).toBe("2026-01-05T14:30:00.000Z"); // 1:30 am
});
