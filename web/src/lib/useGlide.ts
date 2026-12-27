"use client";

import { useLayoutEffect, useRef } from "react";

const last = new WeakMap<Element, { top: number; height: number }>();

/** For the fill behind the selected row of a list. When another row is
 *  selected, the fill in the new row starts from where the old one was and
 *  glides over. The list it belongs to is the nearest `[data-glide]`. */
export function useGlide<T extends HTMLElement>() {
  const fill = useRef<T>(null);
  useLayoutEffect(() => {
    const element = fill.current;
    const list = element?.closest("[data-glide]");
    if (!element || !list) return;
    const from = last.get(list);
    const place = () => ({
      top: element.getBoundingClientRect().top - list.getBoundingClientRect().top,
      height: element.offsetHeight,
    });
    const to = place();
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (from && to.height && !still && from.top !== to.top) {
      element.animate(
        [{ transform: `translateY(${from.top - to.top}px) scaleY(${from.height / to.height})` }, { transform: "none" }],
        { duration: 480, easing: getComputedStyle(element).getPropertyValue("--glide") || "ease-out" },
      );
    }
    last.set(list, to);
    // The row may have moved by the time another is chosen.
    return () => {
      if (element.isConnected) last.set(list, place());
    };
  }, []);
  return fill;
}
