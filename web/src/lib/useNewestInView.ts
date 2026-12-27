"use client";

import { useEffect, useRef } from "react";

/** Keeps the newest message of a chat in view. Returns a ref for the box that
 *  scrolls. It moves that box only, never the page: `scrollIntoView` on the
 *  last message scrolls every ancestor, and on a phone, where the page itself
 *  scrolls, it threw the visitor down to the chat as soon as it loaded.
 *
 *  `changed` is anything that moves the end: a new message, or the composer
 *  under the thread appearing and making the box shorter. A new message opens
 *  its own space over half a second, so the end is followed while it does. */
export function useNewestInView<T extends HTMLElement>(changed: unknown) {
  const box = useRef<T>(null);
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const follow = () => {
      element.scrollTop = element.scrollHeight;
    };
    follow();
    const watcher = new ResizeObserver(follow);
    for (const child of element.children) watcher.observe(child);
    const done = window.setTimeout(() => watcher.disconnect(), 900);
    return () => {
      window.clearTimeout(done);
      watcher.disconnect();
    };
  }, [changed]);
  return box;
}
