"use client";

import { useEffect, useState } from "react";

/** For `data-live` on a list: absent until its first load has settled, so what
 *  was already there does not animate in, and what arrives later does
 *  (DESIGN.md, "Motion"). */
export function useSettled(ready = true, after = 700): "" | undefined {
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    if (!ready) return;
    const timer = window.setTimeout(() => setSettled(true), after);
    return () => window.clearTimeout(timer);
  }, [ready, after]);
  return settled ? "" : undefined;
}
