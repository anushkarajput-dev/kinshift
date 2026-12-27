"use client";

import { useEffect, useState } from "react";
import type { Me } from "./api";

/** The agency's clock, ticking. The API is asked every few seconds and is
 *  always right; between answers the page moves the last one on at the speed
 *  the API gave, so an hour visibly passes in a minute. */
export function useAgencyClock(me: Pick<Me, "now" | "clock_scale"> | null): string | null {
  const [ticked, setTicked] = useState<string | null>(null);
  const now = me?.now ?? null;
  const scale = me?.clock_scale ?? 1;
  useEffect(() => {
    if (!now) return;
    const from = performance.now();
    const timer = window.setInterval(
      () => setTicked(new Date(Date.parse(now) + (performance.now() - from) * scale).toISOString()),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [now, scale]);
  if (!now) return null;
  // Whichever is later: an answer that took a moment must not turn it back.
  return ticked && Date.parse(ticked) > Date.parse(now) ? ticked : now;
}

/** The real time, once the page is running in a browser. Null on the first
 *  draw: the page is built ahead of time and cannot know it. */
export function useRealClock(): string | null {
  const [now, setNow] = useState<string | null>(null);
  useEffect(() => {
    const tick = () => setNow(new Date().toISOString());
    const first = window.setTimeout(tick, 0);
    const timer = window.setInterval(tick, 5000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
    };
  }, []);
  return now;
}
