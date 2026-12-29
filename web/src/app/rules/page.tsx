"use client";

import { useState } from "react";
import { ChangeList } from "@/components/ChangeList";
import { Sheet } from "@/components/Dialog";
import { NoSandbox } from "@/components/NoSandbox";
import { NoDetail, OwnerScreen } from "@/components/OwnerScreen";
import { RuleForm, type Refused } from "@/components/RuleForm";
import { RuleList } from "@/components/RuleList";
import { ApiError, api, type Rule, type RuleBook, type RuleChange } from "@/lib/api";
import { afterSave, broughtForward, edited, searchOf, toSend, typedOf, type Drafts, type Typed } from "@/lib/rules";
import { useAgencyClock } from "@/lib/useClock";
import { useSandbox } from "@/lib/useSandbox";
import { useReloadOn, useTimeline } from "@/lib/useTimeline";
import { useWide } from "@/lib/useWide";

// An answer that set off before a save may arrive after it.
const newer = (next: RuleBook) => (seen: RuleBook | null) => (seen && seen.version > next.version ? seen : next);

/** The owner's rules (spec 013): each one as a form, and every change that was
 *  made. One rule is saved at a time. With room for it the rule is the middle
 *  column; on a phone it is a sheet over the list. */
export default function Rules() {
  const { stage, live, me, problem: startProblem, start } = useSandbox();
  const { events, expired } = useTimeline(live);
  const now = useAgencyClock(me);
  const wide = useWide();

  const [book, setBook] = useState<RuleBook | null>(null);
  const [changes, setChanges] = useState<RuleChange[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Drafts>({});
  const [refused, setRefused] = useState<Record<string, Refused | null>>({});
  const [busy, setBusy] = useState<{ name: string; what: "save" | "back" } | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [nudge, setNudge] = useState(0);

  const signal = events.filter((event) => event.type === "rules.changed").length;
  const load = () =>
    Promise.all([api.rules(), api.rulesHistory()]).then(
      ([found, made]) => {
        setBook(newer(found));
        setChanges((seen) => (seen && seen.length > made.length ? seen : made));
        setProblem(null);
      },
      (error: ApiError) => setProblem(error.message),
    );
  useReloadOn(`${signal}:${nudge}`, load, live);

  function type(rule: Rule, typed: Typed) {
    const next = edited(drafts, rule, typed, book!.version);
    setDrafts(next);
    setSaved(null);
    if (!next[rule.name]) setRefused({ ...refused, [rule.name]: null }); // back to what it was
  }

  async function save(rule: Rule, typed: Typed, what: "save" | "back") {
    const { name } = rule;
    const sent = drafts[name]?.version ?? book!.version;
    setDrafts((all) => edited(all, rule, typed, sent));
    setBusy({ name, what });
    setSaved(null);
    try {
      const found = await api.changeRules(sent, { [name]: toSend(typed) });
      setBook(newer(found));
      setDrafts((all) => afterSave(all, name, typed, { sent, now: found.version }));
      setRefused((all) => ({ ...all, [name]: null }));
      setSaved(name);
      setNudge((n) => n + 1);
    } catch (error) {
      const { status, problems } = error as ApiError;
      // The rules moved on. They are read again, and what was typed stays.
      const found = status === 409 ? await api.rules().catch(() => null) : null;
      if (found) {
        setBook(newer(found));
        setDrafts((all) => broughtForward(all, name, found.version));
        setNudge((n) => n + 1);
      }
      setRefused((all) => ({ ...all, [name]: { why: problems, stale: found !== null } }));
    } finally {
      setBusy(null);
    }
  }

  if (!live || expired) return <NoSandbox stage={stage} expired={expired} problem={startProblem} onStart={start} />;

  const open = book?.rules.find((rule) => rule.name === (picked ?? (wide ? book.rules[0]?.name : null))) ?? null;
  const pick = (name: string | null) => {
    setPicked(name);
    setSaved(null);
  };
  const form = open && book ? (
    <RuleForm
      key={open.name}
      rule={open}
      typed={drafts[open.name]?.typed ?? typedOf(open.value)}
      onType={(typed) => type(open, typed)}
      onSave={() => save(open, drafts[open.name]?.typed ?? typedOf(open.value), "save")}
      onPutBack={() => save(open, typedOf(open.unchanged), "back")}
      busy={busy?.name === open.name ? busy.what : null}
      saved={saved === open.name && !drafts[open.name]}
      refused={refused[open.name] ?? null}
      search={searchOf(book.rules, open.name, drafts)}
    />
  ) : null;

  return (
    <>
      <OwnerScreen
        on="rules"
        me={me}
        now={now}
        name={`Rules: ${me?.agency ?? ""}`}
        waiting={
          <RuleList book={book} drafts={drafts} open={wide ? (open?.name ?? null) : null} onPick={pick} problem={problem} onRetry={() => setNudge((n) => n + 1)} />
        }
        over={
          <p className="mt-auto px-1 text-xs text-muted">
            Everyone here is invented, and so are the prices. In a sandbox you are the owner, so there is no{" "}
            <span className="whitespace-nowrap">sign-in</span>.
          </p>
        }
        detailName="Rule"
        detail={
          !wide ? null : open ? (
            <article className="flex max-w-2xl flex-col gap-6">
              <header className="flex flex-col gap-2">
                <h3 className="title text-3xl leading-tight">{open.title}</h3>
                <p className="max-w-[52ch] text-base">{open.does}</p>
              </header>
              {form}
            </article>
          ) : problem ? null : (
            <NoDetail picked problem={null}>
              {null}
            </NoDetail>
          )
        }
        chat={
          <div className="relative flex min-h-0 flex-col px-4 py-6 sm:px-6 lg:overflow-y-auto lg:overscroll-contain lg:pt-8 lg:pb-4">
            <ChangeList changes={changes} rules={book?.rules ?? []} problem={problem} />
          </div>
        }
      />
      {!wide && open ? (
        <Sheet open onOpenChange={(on) => on || pick(null)} title={open.title} description={open.does}>
          {form}
        </Sheet>
      ) : null}
    </>
  );
}
