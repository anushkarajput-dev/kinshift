"use client";

import { useEffect, useRef, type ReactNode, type RefObject } from "react";
import type { Rings } from "@/lib/story";
import { longDateOf, timeOf } from "@/lib/timeline";
import { Clock } from "./Clock";
import { Logo } from "./Logo";
import { Pair } from "./Pair";

export type Island = { size: "none" | "small" | "open"; title: string; detail: string };

type Props = {
  phone: RefObject<HTMLDivElement | null>;
  /** The time it shows: India's own, or the sandbox's. Never a made-up one. */
  now: string | null;
  /** Lying back until it is the visitor's. */
  resting: boolean;
  rings: Rings;
  island: Island;
  /** The real message, while it is a notification on the lock screen. */
  notice: string | null;
  open: boolean;
  onOpen: () => void;
  /** The conversation, under the lock screen. */
  children: ReactNode;
};

/** A phone, drawn as a real one: metal frame, island, lock screen. What is on
 *  it is real too: the time, the message, the conversation (DESIGN.md, "The
 *  phone"). */
export function Device({ phone, now, resting, rings, island, notice, open, onOpen, children }: Props) {
  // "8:40 pm" as a phone writes it: the hours and minutes, large, without the am or pm.
  const [time, half] = now ? timeOf(now).split(/\s/) : ["", ""];

  // One short shake when a message lands, on the page and, where a real phone
  // is being held, in the hand.
  const buzzed = useRef(false);
  useEffect(() => {
    if (!notice || buzzed.current) return;
    buzzed.current = true;
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) navigator.vibrate?.([40, 60, 40]);
    return () => {
      buzzed.current = false;
    };
  }, [notice]);

  return (
    <div ref={phone} className="device" data-pose={resting ? "rest" : "held"} data-buzz={notice ? "" : undefined}>
      <div className="device-screen">
        <div className="island" data-size={island.size} aria-hidden="true">
          {island.size === "small" ? (
            <span className="flex h-full items-center justify-between pr-3 pl-3 text-xs font-semibold">
              <Pair state={rings} className="on-deep w-9" />
              {island.title}
            </span>
          ) : null}
          {island.size === "open" ? (
            <span className="flex h-full items-center gap-4 px-5">
              <Pair state={rings} className="on-deep w-20 shrink-0" />
              <span className="min-w-0">
                <span className="block text-base font-semibold">{island.title}</span>
                <span className="block truncate text-sm">{island.detail}</span>
              </span>
            </span>
          ) : null}
        </div>

        <div className="lock on-deep" data-open={open ? "" : undefined} aria-hidden={open}>
          <Status>{null}</Status>
          <div className="flex flex-col items-center gap-1 pt-6">
            <span className="h-6 text-base font-medium text-deep-muted">{now ? longDateOf(now) : ""}</span>
            <span className="lock-time h-20">{time ? <Clock text={time} /> : null}</span>
            <span className="h-5 text-sm text-deep-muted">{half ? `${half}, in India` : ""}</span>
          </div>
          <div className="relative z-1 px-3 pt-6">
            {notice ? (
              <button
                type="button"
                onClick={onOpen}
                className="notice flex w-full items-start gap-3 rounded-bubble bg-surface p-3 text-left text-foreground"
              >
                <Logo size={36} />
                <span className="min-w-0 flex-1">
                  <span className="flex justify-between text-sm">
                    <span className="font-semibold">Kinshift</span>
                    <span className="text-muted">now</span>
                  </span>
                  <span className="line-clamp-4 text-sm leading-snug">{notice}</span>
                </span>
              </button>
            ) : (
              <p className="px-6 text-center text-sm text-deep-muted">
                {resting ? "No messages yet. When a shift needs cover, Kinshift writes here." : null}
              </p>
            )}
          </div>
          <Pair state={rings} className="lock-rings" />
          <span className="home-bar absolute bottom-2 self-center" />
        </div>

        <Status>{now ? <Clock text={time} /> : null}</Status>
        <div className="flex min-h-0 flex-1 flex-col" inert={!open}>
          {children}
        </div>
        <span className="home-bar mt-1 mb-2 flex-none self-center" />
      </div>
    </div>
  );
}

/** The row at the top of the screen. The time is real; the signal and the
 *  battery are part of the drawing. */
function Status({ children }: { children: ReactNode }) {
  return (
    <div className="device-status" aria-hidden="true">
      <span className="w-14">{children}</span>
      <svg width="68" height="13" viewBox="0 0 68 13" fill="currentColor">
        <rect y="8" width="3" height="5" rx="1" />
        <rect x="5" y="6" width="3" height="7" rx="1" />
        <rect x="10" y="3" width="3" height="10" rx="1" />
        <rect x="15" width="3" height="13" rx="1" />
        <path d="M30 3.2c2.3 0 4.4.9 6 2.4l-1.2 1.3a6.9 6.9 0 0 0-9.6 0L24 5.6a8.7 8.7 0 0 1 6-2.4Zm0 3.6c1.3 0 2.5.5 3.4 1.4l-1.3 1.3a3 3 0 0 0-4.2 0l-1.3-1.3A4.8 4.8 0 0 1 30 6.8Zm0 3.4 1.5 1.6L30 13l-1.5-1.2Z" />
        <rect x="43.5" y="1" width="21" height="11" rx="3.2" fill="none" stroke="currentColor" strokeOpacity=".45" />
        <rect x="45" y="2.5" width="18" height="8" rx="2" />
        <rect x="65.5" y="4.5" width="2" height="4" rx="1" fillOpacity=".45" />
      </svg>
    </div>
  );
}
