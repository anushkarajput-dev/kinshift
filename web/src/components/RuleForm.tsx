"use client";

import { useId, useState, type ReactNode } from "react";
import type { Rule } from "@/lib/api";
import { wordsFor } from "@/lib/enquiries";
import { isChanged, kindOf, type Typed } from "@/lib/rules";
import { useSettled } from "@/lib/useSettled";
import { Button } from "./Button";
import { DownArrow } from "./ChatParts";
import { Group } from "./Panel";

export type Refused = {
  /** The API's sentences. */
  why: string[];
  /** The rules had moved on, and the ones on the page are the new ones. */
  stale: boolean;
};

type Props = {
  rule: Rule;
  typed: Typed;
  onType: (typed: Typed) => void;
  onSave: () => void;
  onPutBack: () => void;
  busy: "save" | "back" | null;
  /** What is on the form is what was saved a moment ago. */
  saved: boolean;
  refused: Refused | null;
  /** Where each wave falls on a search's line, beside the rules about one. */
  search: number[] | null;
};

/** One rule as a form. The page words nothing about it: what it may be, how it
 *  reads and when a change takes effect are the API's own sentences, and so is
 *  every refusal. Nothing typed is judged here. */
export function RuleForm({ rule, typed, onType, onSave, onPutBack, busy, saved, refused, search }: Props) {
  const about = useId();
  const kind = kindOf(rule);
  const wrong = refused && !refused.stale ? refused : null;
  const field: FieldProps = { rule, typed, onType, wrong: wrong !== null, about };
  return (
    <form
      noValidate
      className="flex flex-col gap-6"
      onSubmit={(event) => {
        event.preventDefault();
        if (!busy) onSave();
      }}
    >
      {refused?.stale ? (
        <Group className="px-4 py-3">
          <div role="alert">
            <p className="text-danger">{refused.why.join(" ")}</p>
            <p>The rule now: {rule.shown}. What you typed is still below.</p>
          </div>
        </Group>
      ) : null}

      <div className="flex flex-col gap-2">
        <Group>
          <div role="group" aria-label={rule.title} aria-describedby={about} className="divide-y divide-border">
            <Fields kind={kind} {...field} />
          </div>
        </Group>
        <div id={about} className="flex max-w-[65ch] flex-col gap-2 px-4">
          {wrong ? (
            <div role="alert" className="flex flex-col gap-1 text-danger">
              {wrong.why.map((sentence) => (
                <p key={sentence}>{sentence}</p>
              ))}
            </div>
          ) : null}
          {/* A refusal that says what the rule may be has said it. */}
          {wrong?.why.some((sentence) => sentence.includes(rule.may_be)) ? null : (
            <p className="text-muted first-letter:uppercase">{`${rule.may_be}.`}</p>
          )}
        </div>
      </div>

      {kind === "shown" ? (
        <p className="px-4">This rule cannot be changed on this page.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button type="submit" kind="primary" busy={busy === "save" && "Saving…"} disabled={busy !== null}>
            <span className="grid">
              <span className={`col-start-1 row-start-1 ${saved ? "invisible" : ""}`}>Save this rule</span>
              {saved ? <span className="col-start-1 row-start-1">Saved</span> : null}
            </span>
          </Button>
          {isChanged(rule) ? (
            <Button onClick={onPutBack} type="button" busy={busy === "back" && "Putting it back…"} disabled={busy !== null}>
              Put back the original
            </Button>
          ) : null}
          <p role="status" className="sr-only">
            {saved ? `Saved. ${rule.title}: ${rule.shown}.` : ""}
          </p>
        </div>
      )}

      <section>
        <h4>Takes effect</h4>
        <p className="max-w-[60ch] text-muted">{rule.takes_effect}</p>
      </section>

      {search && !wrong ? <SearchLine waves={search} /> : null}
    </form>
  );
}

type FieldProps = { rule: Rule; typed: Typed; onType: (typed: Typed) => void; wrong: boolean; about: string };

function Fields({ kind, ...field }: FieldProps & { kind: ReturnType<typeof kindOf> }) {
  switch (kind) {
    case "waves":
      return <Waves {...field} />;
    case "minutes":
      return (
        <Row as="label" name={field.rule.title}>
          <NumberField value={field.typed as string} onType={field.onType} wrong={field.wrong} about={field.about} />
          <span className="text-muted">minutes</span>
        </Row>
      );
    case "hours":
      return <Hours {...field} />;
    case "limit":
      return <Limit {...field} />;
    case "rates":
      return <Rates {...field} />;
    case "areas":
      return <Areas {...field} />;
    default:
      return <p className="px-4 py-3 text-base">{field.rule.shown}</p>;
  }
}

type RowProps = {
  as?: "div" | "label";
  name: ReactNode;
  children: ReactNode;
  /** A second line under the name, beside the control. */
  beside?: ReactNode;
  /** A line under both. */
  under?: ReactNode;
  /** For a row that is only a name and a switch or a round button. */
  short?: boolean;
};

/** One line of a form: its name on the left, its control on the right. */
function Row({ as: Tag = "div", name, children, beside, under, short = false }: RowProps) {
  return (
    <Tag className={`grid grid-cols-[minmax(0,1fr)_auto] content-center items-center gap-x-4 px-4 ${short ? "min-h-12 py-1" : "min-h-16 py-2"}`}>
      <span>{name}</span>
      <span className={`flex items-center gap-2 ${beside ? "row-span-2" : ""}`}>{children}</span>
      {beside ? <span className="col-start-1 -mb-2">{beside}</span> : null}
      {under}
    </Tag>
  );
}

type NumberProps = { value: string; onType: (typed: string) => void; wrong?: boolean; about?: string; label?: string; wide?: boolean; focused?: boolean };

/** Text, and not a number input: that one drops what it cannot read, and what
 *  was typed must reach the API and stay on the page. */
function NumberField({ value, onType, wrong = false, about, label, wide = false, focused = false }: NumberProps) {
  return (
    <input
      type="text"
      inputMode="numeric"
      autoComplete="off"
      autoFocus={focused}
      aria-label={label}
      aria-invalid={wrong || undefined}
      aria-describedby={about}
      value={value}
      onChange={(event) => onType(event.target.value)}
      onFocus={(event) => event.target.select()}
      className={`h-11 rounded-pill border border-border bg-background px-4 text-right text-base tabular-nums aria-invalid:border-danger ${wide ? "w-24" : "w-20"}`}
    />
  );
}

const WAVES = ["First wave", "Second wave", "Third wave", "Fourth wave", "Fifth wave"];
// More rings than this are a row nobody can count, so none are drawn.
const MOST_RINGS = 30;

function Waves({ typed, onType }: FieldProps) {
  const waves = typed as string[];
  const live = useSettled();
  const [added, setAdded] = useState<number | null>(null);
  const last = waves.length < 2;
  return (
    <>
      {waves.map((size, wave) => {
        const asked = /^\d{1,2}$/.test(size.trim()) ? Number(size) : 0;
        const name = WAVES[wave] ?? `Wave ${wave + 1}`;
        return (
          <Row
            key={wave}
            as="label"
            name={name}
            under={
              asked > 0 && asked <= MOST_RINGS ? (
                <span aria-hidden="true" data-live={live} className="col-span-2 flex flex-wrap gap-1 py-1">
                  {Array.from({ length: asked }, (_, ring) => (
                    <span key={ring} className="ring-arrives size-3.5 rounded-pill border-3 border-marigold" />
                  ))}
                </span>
              ) : null
            }
          >
            <NumberField value={size} focused={wave === added} onType={(text) => onType(waves.map((old, at) => (at === wave ? text : old)))} />
          </Row>
        );
      })}
      <div className="flex flex-wrap gap-x-4 px-4">
        <Button
          type="button"
          kind="quiet"
          onClick={() => {
            setAdded(waves.length);
            onType([...waves, waves.at(-1) ?? ""]);
          }}
        >
          Add a wave
        </Button>
        {/* Still there with one wave left, so a keyboard is not left nowhere. */}
        <Button type="button" kind="quiet" aria-disabled={last} className="aria-disabled:cursor-not-allowed aria-disabled:opacity-50" onClick={() => last || onType(waves.slice(0, -1))}>
          Take the last one off
        </Button>
      </div>
    </>
  );
}

const PARTS: Record<string, string> = { from: "From", until: "Until", opens: "Opens", closes: "Closes" };

function Hours({ rule, typed, onType, about }: FieldProps) {
  const hours = typed as Record<string, string>;
  return Object.entries(rule.choices ?? {}).map(([part, offered]) => (
    <Row key={part} as="label" name={PARTS[part] ?? part}>
      {/* The phone's own list of hours, laid over the hour that is chosen. */}
      <span className="picker relative flex h-11 w-28 items-center justify-end gap-2 rounded-pill border border-border bg-background px-4 text-base tabular-nums hover:bg-bubble">
        <span aria-hidden="true">{offered.find(({ value }) => String(value) === hours[part])?.words}</span>
        <DownArrow />
        <select
          value={hours[part]}
          aria-describedby={about}
          onChange={(event) => onType({ ...hours, [part]: event.target.value })}
          className="absolute inset-0 w-full cursor-pointer text-base opacity-0"
        >
          {offered.map(({ value, words }) => (
            <option key={value} value={value}>
              {words}
            </option>
          ))}
        </select>
      </span>
    </Row>
  ));
}

const LIMITS: Record<string, { without: string; with: string; number: string; unit?: string }> = {
  offer_limit: { without: "No limit", with: "A limit", number: "Offers" },
  family_approval: { without: "Off", with: "On", number: "Time to answer", unit: "minutes" },
};

/** Nothing, or a number. "No limit" is a choice of its own: a field left blank
 *  would leave it to be guessed. */
function Limit({ rule, typed, onType, wrong, about }: FieldProps) {
  const words = LIMITS[rule.name];
  const group = useId();
  const [last, setLast] = useState(typeof rule.value === "number" ? String(rule.value) : "");
  const choice = (name: string, on: boolean, choose: () => void) => (
    <Row short as="label" name={name}>
      <input type="radio" name={group} checked={on} onChange={choose} className="size-4" />
    </Row>
  );
  return (
    <>
      {choice(words.without, typed === null, () => onType(null))}
      {choice(words.with, typed !== null, () => onType(last))}
      {typed !== null ? (
        <Row as="label" name={words.number}>
          <NumberField
            value={typed as string}
            wrong={wrong}
            about={about}
            onType={(text) => {
              setLast(text);
              onType(text);
            }}
          />
          {words.unit ? <span className="text-muted">{words.unit}</span> : null}
        </Row>
      ) : null}
    </>
  );
}

function Rates({ rule, typed, onType }: FieldProps) {
  const rates = typed as Record<string, string | null>;
  const [added, setAdded] = useState<string | null>(null);
  const before = (line: string) => {
    const [now, original] = [rule.value, rule.unchanged].map((card) => (card as Record<string, number | null>)[line]);
    return String(now ?? original ?? "");
  };
  return Object.entries(rates).map(([line, amount]) => {
    const name = wordsFor("hours", line);
    return (
      <Row
        key={line}
        name={name}
        beside={
          <Button
            type="button"
            kind="quiet"
            onClick={() => {
              setAdded(amount === null ? line : null);
              onType({ ...rates, [line]: amount === null ? before(line) : null });
            }}
          >
            {amount === null ? "Add this line" : "Take this line off"}
            <span className="sr-only">({name})</span>
          </Button>
        }
      >
        {amount === null ? (
          <span className="text-muted">No line</span>
        ) : (
          <>
            <span className="text-muted">₹</span>
            <NumberField wide value={amount} label={`${name}, rupees a day`} focused={line === added} onType={(text) => onType({ ...rates, [line]: text })} />
            <span className="text-muted">a day</span>
          </>
        )}
      </Row>
    );
  });
}

function Areas({ typed, onType }: FieldProps) {
  const areas = typed as Record<string, boolean>;
  return Object.entries(areas).map(([area, on]) => (
    <Row key={area} short as="label" name={area}>
      <input type="checkbox" role="switch" checked={on} onChange={(event) => onType({ ...areas, [area]: event.target.checked })} className="switch" />
    </Row>
  ));
}

/** A search as a line: a ring where each wave is asked, and the square where
 *  it is given up. It is a picture, and the rules beside it say the same. */
function SearchLine({ waves }: { waves: number[] }) {
  return (
    <section aria-hidden="true">
      <h4 className="title text-xl">How a search runs</h4>
      <div className="relative mx-2 h-12">
        <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
        {waves.map((at, wave) => (
          <span key={wave} style={{ left: `${at}%` }} className="slides absolute top-1/2 size-5 -translate-1/2 rounded-pill border-4 border-marigold bg-background" />
        ))}
        <span className="absolute top-1/2 left-full size-3 -translate-1/2 bg-danger" />
      </div>
      <p className="flex justify-between gap-4 text-xs text-muted">
        <span>The first wave is asked</span>
        <span className="text-right">Nobody said yes: it goes to you</span>
      </p>
    </section>
  );
}
