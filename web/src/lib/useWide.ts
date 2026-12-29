"use client";

import { useSyncExternalStore } from "react";

// Tailwind's `lg`, where the working screens have their three columns.
const query = () => window.matchMedia("(min-width: 64rem)");

function watch(changed: () => void) {
  const wide = query();
  wide.addEventListener("change", changed);
  return () => wide.removeEventListener("change", changed);
}

/** Whether there is room for three columns. Only for what cannot be done in
 *  CSS: whether one thing opens in its column or in a sheet over the page. */
export const useWide = () => useSyncExternalStore(watch, () => query().matches, () => true);
