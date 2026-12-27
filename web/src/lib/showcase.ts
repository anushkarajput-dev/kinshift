// What is on the tablet at the end of the landing page: one evening at the
// made-up agency, in the shapes the API returns. The tablet draws it with the
// real screens' own components, so it cannot fall behind them. Everyone here
// is invented; what Kinshift says is what it has said in a sandbox.

import type { Case, CaseInFull, EnquiryInFull, Me, Message, Person, Shift, TimelineEvent } from "./api";

const on = (day: number, hour: number, minute: number) =>
  new Date(Date.UTC(2026, 11, day, hour, minute) - 5.5 * 3_600_000).toISOString();
const MORNING = on(24, 8, 0);
const EVENING = on(24, 20, 0);

export const NOW = on(23, 20, 52);
export const ME: Me = { agency: "Demo Home Care", clock_scale: 60, now: NOW, reader: "keywords", writer: "fixed" };

const person = (id: string, name: string, role = "caregiver"): Person => ({ id, name, role, language: "hinglish" });
export const PEOPLE: Person[] = [
  person("umesh", "Umesh Z."), person("seema", "Seema F."), person("naresh", "Naresh Z."),
  person("sangeeta", "Sangeeta Y."), person("new1", "New family 1", "enquirer"),
];

const shift = (client: string, caregiver: string, starts_at: string, status = "scheduled"): Shift => ({
  id: client, client, caregiver, starts_at, status, open_offers: 0, reminded: false, escalation_reason: null,
});
export const SHIFTS: Shift[] = [
  shift("Mr Bose", "Farida K.", on(23, 20, 0), "checked_in"),
  shift("Mrs Iyer", "Leela M.", on(23, 20, 0), "checked_in"),
  shift("Mrs Nair", "Gopal T.", on(23, 20, 0), "checked_in"),
  shift("Mrs Arora", "Pooja V.", MORNING),
  shift("Mrs Bajaj", "Mamta P.", MORNING),
  shift("Mrs Gupta", "Umesh Z.", MORNING, "confirmed"),
  shift("Mrs Kapoor", "Kavita B.", MORNING),
  shift("Mrs Malhotra", "Lakshmi C.", MORNING),
  shift("Mrs Saxena", "Kiran T.", MORNING),
  shift("Mr Bhatia", "Geeta W.", EVENING),
  shift("Mr Chopra", "Shanti V.", EVENING),
  shift("Mr Goel", "Rekha S.", EVENING),
];

let count = 0;
const step = (minute: number, type: string, subject: [string, string], reason: string | null, data = {}): TimelineEvent => ({
  id: ++count, type, subject_type: subject[0], subject_id: subject[1], reason, data, at: on(23, 20, minute),
});
const GUPTA: [string, string] = ["shift", "Mrs Gupta"];
const offer = (minute: number, type: string, who: string, reason: string) =>
  step(minute, type, ["offer", who], reason, { shift_id: "Mrs Gupta", caregiver_id: who, wave: 1 });
export const EVENTS: TimelineEvent[] = [
  step(40, "shift.cancelled", GUPTA, "The booked caregiver said they cannot come"),
  step(41, "shift.search_started", GUPTA, "Looking for a replacement, a few people at a time", { deadline: on(23, 21, 26) }),
  offer(41, "offer.sent", "umesh", "Wave 1: reliability 97%, same area, speaks hinglish"),
  offer(41, "offer.sent", "seema", "Wave 1: reliability 96%, same area, speaks hindi"),
  offer(41, "offer.sent", "naresh", "Wave 1: reliability 92%, neighbouring area, speaks english"),
  step(46, "shift.confirmed", GUPTA, "First to say yes", { caregiver_id: "umesh", offer_id: "umesh" }),
  step(46, "message.queued", ["message", "1"], "Telling the family who is coming", {
    body: "Namaste, 24 Dec, 8:00 am ki shift ke liye ab Umesh Z. ji aa rahe hain.",
  }),
];

const CONDITION: Case = {
  id: "condition", kind: "condition", status: "open", reason: "Said yes, with a condition", outcome: null,
  opened_at: on(23, 20, 49), closed_at: null,
  shift: {
    id: "Mrs Sethi", client: "Mrs Sethi", area: "Sector 21", starts_at: MORNING, ends_at: EVENING,
    status: "searching", ended: false, caregiver: null,
  },
  person: { id: "sangeeta", name: "Sangeeta Y.", role: "caregiver" },
  words: ["Haan par 9 baje ke baad"], notes: [],
  chat: { person_id: "sangeeta", name: "Sangeeta Y.", held: false, can_take_over: true, can_write: false },
  actions: ["accept", "turn-down"],
};
export const CASE: CaseInFull = { ...CONDITION, asked: [], caregivers: [], trail: [] };
export const WAITING: Case[] = [
  CONDITION,
  {
    ...CONDITION, id: "uncovered", kind: "uncovered_shift", reason: "Everyone who was asked has declined", person: null, chat: null,
    words: [], opened_at: on(23, 20, 21), shift: { ...CONDITION.shift!, client: "Mrs Tandon", status: "escalated" }, actions: ["assign"],
  },
];
export const SETTLED: Case[] = [
  {
    ...CONDITION, id: "settled", kind: "chat", status: "closed", reason: "The owner took over this chat", outcome: "Handed back to Kinshift",
    shift: null, words: [], person: { id: "naresh", name: "Naresh Z.", role: "caregiver" }, closed_at: on(23, 20, 12), actions: [],
  },
];

const said = (id: number, direction: "in" | "out", minute: number, body: string): Message => ({
  id, direction, body, status: "sent", at: on(23, 20, minute), by_owner: false,
});
export const CONDITION_CHAT: Message[] = [
  said(1, "out", 47, "Namaste Sangeeta Y. ji, 24 Dec, 8:00 am se ek day shift khaali hai (Mrs Sethi, Sector 21). Kya aap aa sakte hain? Haan ya Na likh dijiye."),
  said(2, "in", 49, "Haan par 9 baje ke baad"),
  said(3, "out", 49, "Aapka message mil gaya hai. Coordinator aapse jald baat karenge."),
];
export const UMESH_CHAT: Message[] = [
  said(1, "out", 41, "Namaste Umesh Z. ji, 24 Dec, 8:00 am se ek day shift khaali hai (Mrs Gupta, DLF Phase 2). Kya aap aa sakte hain? Haan ya Na likh dijiye."),
  said(2, "in", 46, "Haan ji"),
  said(3, "out", 46, "Dhanyavaad Umesh Z. ji. 24 Dec, 8:00 am ki shift aapki hai: Mrs Gupta, DLF Phase 2."),
];

const family = (id: string, n: number, minute: number, extra: Partial<EnquiryInFull>): EnquiryInFull => ({
  id, person: { id, name: `New family ${n}` }, stage: "booked",
  details: { hours: "night", area: "Sector 45", start: "2026-12-26", who: "father", preference: "any" }, missing: [],
  price: { hours: "night", amount: 1000, line: "Night, 12 hours: ₹1,000 a day" }, offered: [], callback_at: null,
  handed_over_because: null, outcome: null, opened_at: on(23, 20, minute), closed_at: null,
  chat: { person_id: id, name: `New family ${n}`, held: false, can_take_over: true, can_write: false },
  actions: ["won", "lost"], trail: [], ...extra,
});
export const ENQUIRY = family("new1", 1, 38, { callback_at: on(24, 10, 0) });
export const OPEN: EnquiryInFull[] = [
  family("new2", 2, 48, { stage: "collecting", details: { hours: "full", who: "mother", preference: "female" }, price: null }),
  ENQUIRY,
];
export const CLOSED: EnquiryInFull[] = [
  family("new3", 3, 5, { stage: "closed", outcome: "won", closed_at: on(23, 20, 30), details: { hours: "day", area: "DLF Phase 2", start: "2026-12-24", who: "spouse" } }),
];
export const ENQUIRY_CHAT: Message[] = [
  said(1, "in", 41, "koi bhi chalega"),
  said(2, "out", 41, "Coordinator aapko call karke baaki baat karenge. Kaun sa samay theek rahega: 1) 24 Dec, 10:00 am ya 2) 24 Dec, 10:30 am? 1 ya 2 likh dijiye."),
  said(3, "in", 43, "pehla wala"),
  said(4, "out", 43, "Ji, Dhanyavaad. Coordinator aapko 24 Dec, 10:00 am par call karenge."),
];
