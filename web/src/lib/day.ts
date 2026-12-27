// The next twenty-four hours of the agency, laid out for the strip across the
// top of the sandbox. Pure functions, tested without a browser. The API gives
// each shift's start and not its end, so a shift is drawn where it starts, and
// "under way" means it has started and is still on the API's list.

import type { Shift } from "./api";
import { dayOf } from "./timeline";

export const HOUR = 3_600_000;
/** How much of the day the strip shows ahead of now, in hours. */
export const AHEAD = 25;
/** Rings stacked in one column, and how much of the day a column takes up. */
export const STACK = 3;
const COLUMN = 0.8 * HOUR;

/** India's clock is five and a half hours ahead, all year. */
const INDIA = 5.5 * HOUR;

export type Group = {
  /** When they start. */
  at: string;
  /** Where they are drawn: later than `at` only if the group before is in the way. */
  drawnAt: string;
  shifts: Shift[];
};

export function layDay(shifts: Shift[], now: string): { underWay: Shift[]; ahead: Group[] } {
  const clock = Date.parse(now);
  const started = (shift: Shift) => Date.parse(shift.starts_at) <= clock;
  const starts = [...new Set(shifts.filter((s) => !started(s)).map((s) => s.starts_at))].sort(
    (a, b) => Date.parse(a) - Date.parse(b),
  );
  let taken = -Infinity;
  const ahead = starts.map((at) => {
    const group = shifts.filter((shift) => shift.starts_at === at);
    const drawn = Math.max(Date.parse(at), taken);
    taken = drawn + Math.ceil(group.length / STACK) * COLUMN;
    return { at, drawnAt: drawn === Date.parse(at) ? at : new Date(drawn).toISOString(), shifts: group };
  });
  return { underWay: shifts.filter(started), ahead };
}

export type Mark = { at: string; label: string; midnight: boolean };

/** Every second hour on India's clock. Midnight is named for the day it begins. */
export function dayMarks(now: string): Mark[] {
  const local = Date.parse(now) + INDIA;
  const first = Math.floor(local / (2 * HOUR)) * 2 * HOUR - 2 * HOUR;
  const marks: Mark[] = [];
  for (let at = first; at <= local + (AHEAD + 2) * HOUR; at += 2 * HOUR) {
    const iso = new Date(at - INDIA).toISOString();
    const hour = (at / HOUR) % 24;
    marks.push({
      at: iso,
      midnight: hour === 0,
      label: hour === 0 ? dayOf(iso) : `${hour % 12 || 12} ${hour < 12 ? "am" : "pm"}`,
    });
  }
  return marks;
}

/** The nights the strip can see, eight in the evening to six in the morning. */
export function nightsOf(now: string): { from: string; to: string }[] {
  const local = Date.parse(now) + INDIA;
  // The evening before, if it is not six in the morning yet.
  const midnight = Math.floor(local / (24 * HOUR)) * 24 * HOUR;
  const first = local < midnight + 6 * HOUR ? midnight - 4 * HOUR : midnight + 20 * HOUR;
  return [0, 1].map((n) => ({
    from: new Date(first + n * 24 * HOUR - INDIA).toISOString(),
    to: new Date(first + (n * 24 + 10) * HOUR - INDIA).toISOString(),
  }));
}
