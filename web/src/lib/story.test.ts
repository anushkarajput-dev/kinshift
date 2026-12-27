// What the middle of the sandbox shows, from events shaped like the API's.
import { describe, expect, test } from "vitest";
import type { Person, Shift, TimelineEvent } from "./api";
import { aboutShift, initialsOf, named, ringsOf, storyOf, storyTitle } from "./story";
import { knownStatuses } from "./timeline";

const AT = "2026-01-05T09:00:00+00:00";
const shift = (id: string, status: string, caregiver: string | null = null): Shift => ({
  id, client: id === "s1" ? "Mrs Gupta" : "Mr Rao", starts_at: AT, status, caregiver, open_offers: 0, reminded: false,
  escalation_reason: null,
});
let next = 0;
const event = (type: string, subject: [string, string], data: Record<string, unknown> = {}): TimelineEvent => ({
  id: ++next, type, subject_type: subject[0], subject_id: subject[1], reason: null, data, at: AT,
});
const PEOPLE: Person[] = [
  { id: "p1", name: "Umesh Z.", role: "caregiver", language: "hinglish" },
  { id: "p2", name: "Seema F.", role: "caregiver", language: "hindi" },
];
const offer = (type: string, id: string, person: string, on = "s1") =>
  event(type, ["offer", id], { shift_id: on, caregiver_id: person, wave: 1 });

describe("which shift is in the middle", () => {
  test("none, while nothing has gone wrong", () => {
    const routine = [event("sandbox.created", ["x", "x"]), event("shift.checked_in", ["shift", "s1"])];
    expect(storyOf(routine, [shift("s1", "checked_in", "Umesh Z.")], PEOPLE)).toBeNull();
    expect(storyOf([], null, null)).toBeNull();
  });

  test("the one the latest trouble was about, even when an offer says so", () => {
    const events = [event("shift.cancelled", ["shift", "s1"]), event("shift.cancelled", ["shift", "s2"]), offer("offer.sent", "o1", "p1")];
    expect(storyOf(events, [shift("s1", "searching"), shift("s2", "searching")], PEOPLE)?.shift.id).toBe("s1");
  });

  test("a routine step on another shift does not take its place", () => {
    const events = [event("shift.cancelled", ["shift", "s1"]), event("shift.reminder_sent", ["shift", "s2"])];
    expect(storyOf(events, [shift("s1", "open"), shift("s2", "scheduled", "Seema F.")], PEOPLE)?.shift.id).toBe("s1");
  });

  test("a shift that has left the board is not shown", () => {
    expect(storyOf([event("shift.cancelled", ["shift", "gone"])], [shift("s1", "scheduled", "Umesh Z.")], PEOPLE)).toBeNull();
  });
});

describe("who was asked", () => {
  const search = (deadline: string) => event("shift.search_started", ["shift", "s1"], { deadline });

  test("each person once, with their latest answer", () => {
    const events = [
      search("2026-01-05T10:00:00+00:00"), offer("offer.sent", "o1", "p1"), offer("offer.sent", "o2", "p2"),
      offer("offer.accepted", "o1", "p1"), offer("offer.withdrawn", "o2", "p2"),
    ];
    const story = storyOf(events, [shift("s1", "confirmed", "Umesh Z.")], PEOPLE);
    expect(story?.asked.map((a) => [a.name, a.said])).toEqual([["Umesh Z.", "Said yes"], ["Seema F.", "No longer needed"]]);
  });

  // The API records one event when a shift is confirmed. The offers that lose
  // are closed with it and get no event of their own.
  const answers = (last: TimelineEvent, status: string) =>
    storyOf([search("a"), offer("offer.sent", "o1", "p1"), offer("offer.sent", "o2", "p2"), last], [shift("s1", status, "Umesh Z.")], PEOPLE)
      ?.asked.map((a) => a.said);

  test("a confirmed shift: the winner said yes, and nobody still looks asked", () => {
    const confirmed = event("shift.confirmed", ["shift", "s1"], { caregiver_id: "p1", offer_id: "o1" });
    expect(answers(confirmed, "confirmed")).toEqual(["Said yes", "No longer needed"]);
  });

  test("a search that ran out: whoever had not answered did not answer", () => {
    expect(answers(event("shift.escalated", ["shift", "s1"]), "escalated")).toEqual(["Did not answer", "Did not answer"]);
  });

  test("the caregiver who comes back: the others are no longer needed", () => {
    expect(answers(event("shift.reclaimed", ["shift", "s1"], { caregiver_id: "p9" }), "scheduled")).toEqual(["No longer needed", "No longer needed"]);
  });

  test("a second search starts the list again", () => {
    const events = [search("a"), offer("offer.sent", "o1", "p1"), search("b"), offer("offer.sent", "o2", "p2")];
    expect(storyOf(events, [shift("s1", "searching")], PEOPLE)?.asked.map((a) => a.name)).toEqual(["Seema F."]);
  });

  test("the time it gives up is shown only while it is still asking", () => {
    const events = [search("2026-01-05T10:00:00+00:00")];
    expect(storyOf(events, [shift("s1", "searching")], PEOPLE)?.until).toBe("2026-01-05T10:00:00+00:00");
    expect(storyOf(events, [shift("s1", "confirmed", "Umesh Z.")], PEOPLE)?.until).toBeNull();
  });

  test("somebody not in the list of people yet is still shown", () => {
    const events = [search("a"), offer("offer.sent", "o1", "stranger")];
    expect(storyOf(events, [shift("s1", "searching")], PEOPLE)?.asked[0].name).toBe("A caregiver");
  });
});

describe("a step says who it is about", () => {
  test("the caregiver its data names", () => {
    const [asked, opened] = named([offer("offer.sent", "o1", "p1"), event("shift.opened", ["shift", "s1"])], PEOPLE);
    expect(asked.who).toBe("Umesh Z.");
    expect(opened.who).toBeUndefined();
  });

  test("a name the API gave is kept, and nobody is invented", () => {
    const given = { ...offer("offer.sent", "o1", "p1"), who: "Lakshmi N." };
    expect(named([given], PEOPLE)[0].who).toBe("Lakshmi N.");
    expect(named([offer("offer.sent", "o1", "stranger")], PEOPLE)[0].who).toBeUndefined();
    expect(named([offer("offer.sent", "o1", "p1")], null)[0].who).toBeUndefined();
  });
});

describe("words and rings for a status", () => {
  test.each(knownStatuses)("%s has a sentence that names the family", (status) => {
    expect(storyTitle(shift("s1", status, "Umesh Z."))).toContain("Mrs Gupta’s shift");
  });

  test("the rings are linked only when somebody is on the shift", () => {
    expect(ringsOf({ status: "searching", caregiver: null })).toBe("looking");
    expect(ringsOf({ status: "open", caregiver: null })).toBe("open");
    expect(ringsOf({ status: "escalated", caregiver: null })).toBe("failed");
    expect(ringsOf({ status: "confirmed", caregiver: "Umesh Z." })).toBe("linked");
    expect(ringsOf({ status: "a new one", caregiver: null })).toBe("open");
  });

  test("a status the page has never heard of still gets a title", () => {
    expect(storyTitle(shift("s1", "a new one"))).toBe("Mrs Gupta’s shift");
  });
});

test.each([["Umesh Z.", "UZ"], ["Mrs Gupta", "G"], ["Mr. Rao", "R"], ["New family 1", "N1"], ["सुनीता गुप्ता", "सग"], ["", ""]])(
  "initials of %s are %s", (name, letters) => expect(initialsOf(name)).toBe(letters));

// Seen when the landing demo was played twice: the second shift's list still
// ended with the first shift's replacement.
describe("the steps of one shift", () => {
  test("its own steps and its offers, and nothing of another shift", () => {
    const events = [
      event("shift.cancelled", ["shift", "s1"]),
      offer("offer.sent", "o1", "p1", "s1"),
      event("shift.confirmed", ["shift", "s1"], { offer_id: "o1" }),
      event("shift.cancelled", ["shift", "s2"]),
      offer("offer.sent", "o2", "p2", "s2"),
    ];
    expect(aboutShift(events, "s2")).toEqual(events.slice(3));
  });

  test("none, while no shift is being played", () => {
    expect(aboutShift([event("sandbox.created", ["x", "x"])], null)).toEqual([]);
  });
});
