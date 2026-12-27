"use client";

import { useState, type CSSProperties } from "react";
import type { Shift } from "@/lib/api";
import { AHEAD, dayMarks, HOUR, layDay, nightsOf } from "@/lib/day";
import { ringsOf } from "@/lib/story";
import { timeOf } from "@/lib/timeline";
import { useSettled } from "@/lib/useSettled";
import { Pair } from "./Pair";

type Props = {
  shifts: Shift[] | null;
  /** The agency's clock. */
  now: string;
  /** The shift in the middle of the screen: drawn in colour. */
  showing: string | null;
  /** While a search runs: when it gives up. */
  until: string | null;
};

/** The agency's day, sliding towards now at its real speed, an hour a minute.
 *  Every shift is a pair of rings at the hour it starts; when its hour comes
 *  it goes under way. Quiet ones are grey, so the one in trouble is the only
 *  colour. A picture only: the list of shifts below says the same in words. */
export function Day({ shifts, now, showing, until }: Props) {
  // Everything is placed from the first time seen, and the whole day slides.
  const [origin] = useState(now);
  const live = useSettled(shifts !== null, 900);
  const at = (iso: string) => `${((Date.parse(iso) - Date.parse(origin)) / (AHEAD * HOUR)) * 100}%`;
  const { underWay, ahead } = layDay(shifts ?? [], now);
  const rings = (shift: Shift) => <Rings key={shift.id} shift={shift} lit={shift.id === showing || ringsOf(shift) !== "linked"} />;

  return (
    <div className="day flex h-24 shrink-0 overflow-hidden border-b border-border bg-daylight" aria-hidden="true" data-live={live}>
      <div className="day-now relative z-1 flex w-28 shrink-0 flex-col justify-between bg-daylight px-2 pt-3 pb-1 lg:w-40 lg:pl-6">
        <span className="day-stack">{underWay.map(rings)}</span>
        <span className="text-xs whitespace-nowrap text-muted">{shifts && !underWay.length ? "None under way" : "Under way"}</span>
      </div>
      <div className="relative min-w-0 flex-1">
        <div className="day-track" style={{ "--gone": at(now) } as CSSProperties}>
          {nightsOf(now).map(({ from, to }) => (
            <span key={from} className="day-night" style={{ left: at(from), right: `calc(100% - ${at(to)})` }} />
          ))}
          {dayMarks(now).map((mark) => (
            <span
              key={mark.at}
              className={`day-mark text-xs whitespace-nowrap ${mark.midnight ? "font-semibold" : "text-muted"}`}
              data-past={Date.parse(mark.at) < Date.parse(now) ? "" : undefined}
              style={{ left: at(mark.at) }}
            >
              <span>{mark.label}</span>
            </span>
          ))}
          {ahead.map((group) => (
            <span key={group.at} className="day-stack absolute top-3 pl-1" style={{ left: at(group.drawnAt) }}>
              {group.shifts.map(rings)}
            </span>
          ))}
          {until && Date.parse(until) > Date.parse(now) ? (
            <span className="day-until text-xs font-semibold whitespace-nowrap" style={{ left: at(until) }}>
              Asking until {timeOf(until)}
            </span>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function Rings({ shift, lit }: { shift: Shift; lit: boolean }) {
  return (
    <span className="day-rings" data-lit={lit ? "" : undefined}>
      <Pair state={ringsOf(shift)} className="w-8" />
    </span>
  );
}
