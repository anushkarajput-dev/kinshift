"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { FAMILY, LANES, LAST, MOMENTS, SAID, STEPS } from "@/lib/exchange";
import { useSettled } from "@/lib/useSettled";
import { Avatar } from "./Avatar";
import { Button } from "./Button";
import { Clock } from "./Clock";
import { Pair } from "./Pair";
import { ToneLabel } from "./StatusLabel";

const COLUMN = ["xl:col-start-2", "xl:col-start-3", "xl:col-start-4", "xl:col-start-5", "xl:col-start-6"];
const LANGUAGE = { hinglish: "hi-Latn", hindi: "hi", english: "en" };

/** "How a shift gets refilled": eight minutes at an agency, with a lane for
 *  each person's chat. It plays once, the first time it is seen; after that
 *  the time is the visitor's to drag (DESIGN.md, "Motion", 5). What has not
 *  been said yet is there in outline, so nothing jumps and nothing is blank. */
export function Refill() {
  // Built, and without scripts, it is the whole story. A browser winds it back.
  const [at, setAt] = useState(LAST);
  const [playing, setPlaying] = useState(false);
  const player = useRef<HTMLDivElement>(null);
  const live = useSettled();

  useEffect(() => {
    if (!player.current || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const watcher = new IntersectionObserver(
      ([seen]) => {
        setAt(0);
        if (!seen.isIntersecting) return;
        setPlaying(true);
        watcher.disconnect();
      },
      { rootMargin: "0px 0px -30% 0px" },
    );
    watcher.observe(player.current);
    return () => watcher.disconnect();
  }, []);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(
      () => (at < LAST ? setAt(at + 1) : setPlaying(false)),
      at < LAST ? 900 : 0,
    );
    return () => window.clearTimeout(timer);
  }, [playing, at]);

  const now = MOMENTS[at];
  function press() {
    if (!playing && at === LAST) setAt(0);
    setPlaying(!playing);
  }

  return (
    <section id="how" className="scroll-mt-14 bg-background" data-live={live}>
      <div className="mx-auto max-w-landing px-4 py-16 sm:px-6 lg:px-8 lg:pt-12 lg:pb-16">
        <h2 className="title text-4xl lg:text-5xl">How a shift gets refilled.</h2>

        <div ref={player} className="mt-8 grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-6 gap-y-4 rounded-tile bg-surface p-4 sm:p-6 lg:mt-6 lg:grid-cols-[auto_auto_auto_minmax(0,1fr)_auto] lg:gap-x-8 lg:px-8 lg:py-4">
          <Pair state={now.rings} family={FAMILY} caregiver={now.caregiver} className="w-32" />
          <div className="flex flex-col gap-1">
            <span className="text-lg leading-snug font-semibold lg:text-xl"><span className="inline-block">{FAMILY},</span> <span className="inline-block">Thu 8:00 am</span></span>
            <span className="overflow-hidden text-base">
              <span key={now.label} className="roll">
                <ToneLabel label={now.label} tone={now.tone} />
              </span>
            </span>
          </div>
          <Clock text={now.time} className="title text-3xl lg:text-4xl" />
          <input
            type="range"
            min={0}
            max={LAST}
            value={at}
            onChange={(event) => {
              setPlaying(false);
              setAt(Number(event.target.value));
            }}
            aria-label="Time"
            aria-valuetext={`${now.time}. ${STEPS[now.step]?.what ?? "Nothing has happened yet."}`}
            className="scrub col-span-2 row-start-3 w-full lg:col-span-1 lg:col-start-4 lg:row-start-1"
            style={{ "--at": `${(at / LAST) * 100}%` } as CSSProperties}
          />
          <Button className="justify-self-end lg:col-start-5" onClick={press}>
            {playing ? "Pause" : at === LAST ? "Play again" : "Play"}
          </Button>
        </div>

        {/* The people, over their lanes. Narrower than that, each message says whose it is. */}
        <ul className="mt-6 hidden grid-cols-[15rem_repeat(5,minmax(0,1fr))] gap-x-6 pb-4 xl:grid">
          {LANES.map((lane, index) => (
            <li key={lane.id} className={`flex items-center gap-3 ${COLUMN[index]}`}>
              <Avatar name={lane.name.replace("’s family", "")} size="small" />
              <span className="min-w-0 leading-tight">
                <span className="block text-base leading-tight font-semibold">{lane.name}</span>
                <span className="block text-xs text-muted">{lane.what}</span>
              </span>
            </li>
          ))}
        </ul>

        <ol className="mt-8 xl:mt-0">
          {STEPS.map((step, index) => (
            <li
              key={step.what}
              className="grid gap-x-6 gap-y-6 border-t border-border py-8 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-[15rem_repeat(5,minmax(0,1fr))] xl:py-4"
            >
              <div className="sm:col-span-2 lg:col-span-3 xl:col-span-1">
                <h3 className={`text-2xl leading-tight transition-colors duration-480 xl:text-xl ${now.step >= index ? "" : "text-muted"}`}>
                  {step.what}
                </h3>
                <p className="mt-2 max-w-[44ch] text-base text-muted xl:text-sm">{step.detail}</p>
              </div>
              {LANES.map((lane, column) => {
                const said = SAID.filter((one) => one.lane === lane.id && MOMENTS[one.at].step === index);
                if (!said.length) return null;
                return (
                  <div key={lane.id} className={`flex min-w-0 flex-col gap-2 xl:row-start-1 ${COLUMN[column]}`}>
                    <span className="flex items-center gap-2 text-sm xl:hidden">
                      <Avatar name={lane.name.replace("’s family", "")} size="small" />
                      <span className="font-semibold">{lane.name}</span>
                    </span>
                    {said.map((one) => (
                      <p
                        key={one.at}
                        lang={LANGUAGE[lane.language]}
                        data-on={at >= one.at ? "" : undefined}
                        className={`moment bubble on-page tail rounded-bubble px-4 py-2 text-base leading-snug xl:text-sm xl:leading-snug ${
                          one.from === "them" ? "left fill-other mr-8 self-start" : "right fill-own ml-4 self-end xl:ml-0"
                        }`}
                      >
                        <span className="sr-only">{one.from === "them" ? `${lane.name}: ` : "Kinshift: "}</span>
                        {one.text}
                      </p>
                    ))}
                  </div>
                );
              })}
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
