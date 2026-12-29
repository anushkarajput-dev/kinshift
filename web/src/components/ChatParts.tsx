"use client";

import type { ReactNode, RefObject } from "react";
import type { Person } from "@/lib/api";
import { grouped } from "@/lib/useSandbox";
import { Avatar } from "./Avatar";

type HeadProps = {
  /** What choosing somebody here means: "Write as", "Chat with". */
  label: string;
  people: Person[] | null;
  chosen: string;
  onPick: (personId: string) => void;
  /** Shown while nobody is chosen. */
  nobody?: string;
  children?: ReactNode;
};

/** The top of a chat, built like the top of a conversation on a phone: who it
 *  is with. The name is also the control that changes who, so a native select
 *  lies over it, invisible, and does the work. */
export function ChatHead({ label, people, chosen, onPick, nobody, children }: HeadProps) {
  const person = people?.find((one) => one.id === chosen);
  const name = person?.name ?? nobody ?? "";
  return (
    <div className="flex flex-col items-center gap-2 border-b border-border px-4 pt-4 pb-3 text-center">
      <label className="picker relative flex flex-col items-center gap-1 rounded-panel px-4 py-1 hover:bg-bubble">
        <Avatar name={person?.name ?? ""} />
        <span className="text-xs text-muted">{label}</span>
        <span aria-hidden="true" className="flex items-center gap-1 text-base font-semibold">
          {name}
          <DownArrow />
        </span>
        <select
          value={chosen}
          onChange={(event) => onPick(event.target.value)}
          disabled={!people}
          className="absolute inset-0 w-full cursor-pointer text-base opacity-0"
        >
          {nobody ? (
            <option value="" disabled>
              {nobody}
            </option>
          ) : null}
          {grouped(people).map(([group, members]) => members.length === 0 ? null : (
            <optgroup key={group} label={group}>
              {members.map((one) => (
                <option key={one.id} value={one.id}>
                  {one.name}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
      {children}
    </div>
  );
}

type ComposerProps = {
  /** For a screen reader: whose words these are, or who they are for. */
  label: string;
  value: string;
  onChange: (text: string) => void;
  onSend: () => void;
  sending: boolean;
  disabled?: boolean;
  placeholder?: string;
  field?: RefObject<HTMLInputElement | null>;
};

/** The message field of a phone: one pill with the send button inside it. The
 *  button fills with colour once there is something to send. */
export function Composer({ label, value, onChange, onSend, sending, disabled = false, placeholder = "Message", field }: ComposerProps) {
  const ready = value.trim().length > 0 && !sending;
  return (
    <form
      className="field flex h-11 items-center gap-2 rounded-pill border border-border bg-surface pr-1 pl-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready) onSend();
      }}
    >
      <label className="min-w-0 flex-1">
        <span className="sr-only">{label}</span>
        <input
          ref={field}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          maxLength={1000}
          disabled={disabled}
          placeholder={placeholder}
          className="w-full bg-transparent text-base text-foreground outline-none placeholder:text-muted disabled:opacity-60"
        />
      </label>
      <button
        type="submit"
        aria-label="Send"
        aria-busy={sending}
        disabled={!ready}
        className={`grid size-9 shrink-0 place-items-center rounded-pill transition duration-240 ease-spring active:scale-90 ${
          ready ? "send scale-100 bg-accent text-accent-foreground" : "scale-90 bg-bubble text-muted"
        }`}
      >
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
          <path d="M8 13.5v-11M3 7.2 8 2.3l5 4.9" />
        </svg>
      </button>
    </form>
  );
}

/** The small arrow beside words that can be changed. */
export function DownArrow() {
  return (
    <svg aria-hidden="true" width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m2.5 4.5 3.5 3.5 3.5-3.5" />
    </svg>
  );
}
