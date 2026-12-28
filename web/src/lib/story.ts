// What is happening to the shift in the middle of the sandbox, worked out from
// the timeline and the board. Pure functions, so they are tested without a
// browser. Nothing is decided here: every status, time and reason is the API's,
// and this file only picks which shift to show and gives its status a sentence.

import type { Person, Shift, TimelineEvent } from "./api";
import type { Tone } from "./timeline";

/** How the two rings stand (DESIGN.md, "Two linked rings"). */
export type Rings = "linked" | "open" | "looking" | "failed";

export type AskedNow = { id: string; name: string; said: string; tone: Tone; wave: number | null };
export type Story = {
  shift: Shift;
  rings: Rings;
  title: string;
  /** Asked in the latest search, the first asked first. */
  asked: AskedNow[];
  /** While a search runs: when it gives up and passes the shift to the owner. */
  until: string | null;
};

// Steps that happen to a shift that is in trouble, or was. Reminders and
// arrivals are routine: they do not take the middle of the screen.
const TROUBLE = /^(shift\.(cancelled|opened|search_started|confirmed|escalated|unfilled|reclaimed)|offer\.)/;

const shiftIdOf = (event: TimelineEvent): string | null =>
  event.subject_type === "shift" ? event.subject_id : typeof event.data?.shift_id === "string" ? event.data.shift_id : null;

const RINGS: Record<string, Rings> = {
  open: "open",
  searching: "looking",
  awaiting_family: "looking",
  escalated: "failed",
  unfilled: "failed",
  cancelled: "failed",
};

/** A status this page has never heard of is shown as a shift with someone on it
 *  if it has a caregiver, and as an open one if it has not. */
export const ringsOf = (shift: Pick<Shift, "status" | "caregiver">): Rings =>
  RINGS[shift.status] ?? (shift.caregiver ? "linked" : "open");

const TITLES: Record<string, (client: string, caregiver: string) => string> = {
  scheduled: (client, caregiver) => `${caregiver} is booked for ${client}’s shift`,
  open: (client) => `${client}’s shift needs cover`,
  searching: (client) => `Asking who can cover ${client}’s shift`,
  awaiting_family: (client) => `Asking the family who may cover ${client}’s shift`,
  confirmed: (client, caregiver) => `${caregiver} has ${client}’s shift`,
  checked_in: (client, caregiver) => `${caregiver} has arrived for ${client}’s shift`,
  completed: (client) => `${client}’s shift is done`,
  escalated: (client) => `${client}’s shift is with the owner`,
  unfilled: (client) => `Nobody could be found for ${client}’s shift`,
  cancelled: (client) => `${client}’s shift was cancelled`,
};

export const storyTitle = (shift: Shift): string =>
  (TITLES[shift.status] ?? ((client: string) => `${client}’s shift`))(shift.client, shift.caregiver ?? "Someone");

const SAID: Record<string, { said: string; tone: Tone }> = {
  "offer.sent": { said: "Asked", tone: "warning" },
  "offer.accepted": { said: "Said yes", tone: "success" },
  "offer.declined": { said: "Said no", tone: "neutral" },
  "offer.conditional": { said: "Said yes, with a condition", tone: "warning" },
  "offer.expired": { said: "Did not answer", tone: "neutral" },
  "offer.withdrawn": { said: "No longer needed", tone: "neutral" },
};

// When a search ends, the API closes the offers still out with one event about
// the shift, and none about each offer. What became of them follows from it.
const ENDS: Record<string, { said: string; tone: Tone }> = {
  "shift.confirmed": SAID["offer.withdrawn"],
  "shift.reclaimed": SAID["offer.withdrawn"],
  "shift.escalated": SAID["offer.expired"],
};

/** The shift something last went wrong with, or was last put right, or null
 *  while nothing has. */
export function storyOf(events: TimelineEvent[], shifts: Shift[] | null, people: Person[] | null): Story | null {
  const board = new Map(shifts?.map((shift) => [shift.id, shift]));
  const latest = events.findLast((event) => TROUBLE.test(event.type) && board.has(shiftIdOf(event) ?? ""));
  const shift = latest && board.get(shiftIdOf(latest) as string);
  if (!shift) return null;

  const about = events.filter((event) => shiftIdOf(event) === shift.id);
  const search = about.findLastIndex((event) => event.type === "shift.search_started");
  const names = new Map(people?.map((person) => [person.id, person.name]));
  const asked = new Map<string, AskedNow>();
  for (const event of about.slice(search + 1)) {
    if (ENDS[event.type]) {
      for (const [id, person] of asked) {
        if (id === event.data?.offer_id) asked.set(id, { ...person, ...SAID["offer.accepted"] });
        else if (person.said === SAID["offer.sent"].said) asked.set(id, { ...person, ...ENDS[event.type] });
      }
    }
    const words = SAID[event.type];
    if (!words || !event.subject_id) continue;
    const before = asked.get(event.subject_id);
    asked.set(event.subject_id, {
      id: event.subject_id,
      name: before?.name ?? names.get(String(event.data.caregiver_id)) ?? "A caregiver",
      wave: before?.wave ?? (typeof event.data.wave === "number" ? event.data.wave : null),
      ...words,
    });
  }
  const deadline = about[search]?.data.deadline;
  return {
    shift,
    rings: ringsOf(shift),
    title: storyTitle(shift),
    asked: search < 0 ? [] : [...asked.values()],
    until: shift.status === "searching" && typeof deadline === "string" ? deadline : null,
  };
}

/** The steps of one shift and of its offers. */
export const aboutShift = (events: TimelineEvent[], shiftId: string | null): TimelineEvent[] =>
  shiftId === null ? [] : events.filter((event) => shiftIdOf(event) === shiftId);

/** Steps with the name of the caregiver each is about. The timeline carries
 *  ids; the names are in the list of people the page already has. */
export function named(events: TimelineEvent[], people: Person[] | null): TimelineEvent[] {
  const names = new Map(people?.map((person) => [person.id, person.name]));
  return events.map((event) => {
    const who = event.who ?? names.get(String(event.data?.caregiver_id));
    return who ? { ...event, who } : event;
  });
}

/** One or two letters for a person. A title is not part of a name. */
export function initialsOf(name: string): string {
  const words = name.replace(/^(mr|mrs|ms|dr)\.?\s+/i, "").split(/\s+/).filter(Boolean);
  const letters = words.length > 1 ? [words[0], words[words.length - 1]] : words;
  return letters.map((word) => word.charAt(0).toUpperCase()).join("");
}
