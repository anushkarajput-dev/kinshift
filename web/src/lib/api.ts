// Everything the pages know about the API. The pages decide nothing (spec 003,
// rule 14): they show what these calls return and send what the visitor did.

export type TimelineEvent = {
  id: number;
  type: string;
  subject_type: string | null;
  subject_id: string | null;
  reason: string | null;
  data: Record<string, unknown>;
  at: string;
  /** In a case's trail: the person the step is about, when it is about one. */
  who?: string | null;
};

export type Shift = {
  id: string;
  client: string;
  starts_at: string;
  status: string;
  caregiver: string | null;
  open_offers: number;
  reminded: boolean;
  escalation_reason: string | null;
};

export type Person = { id: string; name: string; role: string; language: string };
export type Message = {
  id: number;
  direction: "in" | "out";
  body: string;
  /** "held" is a message that arrived while the owner holds the chat. */
  status: string;
  at: string;
  /** Written by the owner in the console, not by the agent. */
  by_owner: boolean;
};

/** Something waiting for the owner (spec 004). `actions` is what may be done to
 *  it right now, most useful first: the page offers exactly that list. */
export type Case = {
  id: string;
  kind: string; // uncovered_shift, condition or chat
  status: "open" | "closed";
  reason: string;
  outcome: string | null;
  opened_at: string;
  closed_at: string | null;
  shift: {
    id: string; client: string; area: string; starts_at: string; ends_at: string;
    status: string; ended: boolean; caregiver: string | null;
  } | null;
  person: { id: string; name: string; role: string } | null;
  /** What the person wrote that brought the case here. */
  words: string[];
  /** `by` is the id of the person who wrote it. */
  notes: { reason?: string; by?: string | null; messages: string[] }[];
  chat: { person_id: string; name: string; held: boolean; can_take_over: boolean; can_write: boolean } | null;
  actions: string[];
};
export type Asked = { id: string; name: string; said: string; wave: number; search: number };
/** A caregiver the owner could assign: where they stand ("The agent would not
 *  ask them") and one line on why. The list comes grouped by standing. */
export type Candidate = { id: string; name: string; can_assign: boolean; standing: string; line: string };
export type CaseInFull = Case & { trail: TimelineEvent[]; asked: Asked[]; caregivers: Candidate[] };
export type ChatState = {
  person: { id: string; name: string; role: string };
  held: boolean;
  can_take_over: boolean;
  can_write: boolean;
  case_id: string | null;
};
/** Someone who is not a client yet, and what the front desk has learned from
 *  them (spec 005). `actions` is what the owner may do to it right now. */
export type Enquiry = {
  id: string;
  person: { id: string; name: string };
  stage: string; // collecting, choosing, booked, handed_over or closed
  /** hours, area, start, who and preference, each only once it is known. */
  details: Record<string, string>;
  /** The needed details not known yet, in the order they are asked for. */
  missing: string[];
  /** The price told, with the rate card's own line for it. */
  price: { hours: string; amount: number; line: string } | null;
  /** Callback times offered and not yet picked. */
  offered: string[];
  callback_at: string | null;
  handed_over_because: string | null;
  outcome: string | null; // won, lost or not_served, once closed
  opened_at: string;
  closed_at: string | null;
  chat: { person_id: string; name: string; held: boolean; can_take_over: boolean; can_write: boolean };
  actions: string[];
};
export type EnquiryInFull = Enquiry & { trail: TimelineEvent[] };
/** Where in a message an applicant's own words are. The positions count
 *  characters as Python does (see `cut` in applications.ts). */
export type Quote = { text: string; message_id: number; start: number; end: number };
export type ApplicationFact = {
  question: string;
  label: string;
  state: string; // answered, not_answered, asked or waiting
  said: string | null;
};
/** Someone who wants to work as a caregiver, and their interview (specs 008
 *  and 009). Every label and every action is the API's. */
export type Application = {
  id: string;
  person: { id: string; name: string };
  stage: string; // interviewing, ready, shortlisted or closed
  stage_label: string;
  asked: string | null;
  facts: ApplicationFact[];
  answered: number;
  of: number;
  opened_at: string;
  finished_at: string | null;
  decided_at: string | null;
  chat: { person_id: string; name: string; held: boolean; can_take_over: boolean; can_write: boolean };
  /** Whether the two situations were held against the checklist, and by what. */
  checked: { state: string; label: string; by: string | null; caution: string | null };
  actions: string[];
};
export type ChecklistItem = { item: string; says: string; mark: string | null; mark_label: string | null; quote: Quote | null };
export type ApplicationQuestion = ApplicationFact & {
  asked: string;
  times_asked: number;
  /** The exact messages behind the answer. */
  messages: { id: number; body: string; at: string }[];
  checklist: ChecklistItem[];
  /** "2 of 4 found". No screen shows it: it is the nearest thing to a score. */
  found: string | null;
};
export type ApplicationInFull = Application & { questions: ApplicationQuestion[] };

/** What a caregiver was asked after a visit (spec 010). */
export type Report = {
  id: string;
  state: string; // open, finished or problem
  answered: number;
  shift: { id: string; client: string; area: string; starts_at: string; ends_at: string; status: string };
  caregiver: { id: string; name: string };
  case_id: string | null;
};
export type ReportQuestion = {
  key: string;
  question: string;
  answer: string | null; // yes, no, written or not_answered
  /** How many times it was asked. */
  asked: number;
  said: string[];
};
export type CareCase = Case & { family_line: { due_at: string | null; told_at: string | null } | null };
export type ReportInFull = Report & {
  questions: ReportQuestion[];
  case: CareCase | null;
  /** The note to the family: null until it is decided or held. */
  note: { state: string; why: string | null; at: string | null; family: { id: string; name: string } | null; said: string | null } | null;
};
/** One client's family and one week (spec 011). `how` is in words. */
export type Weekly = {
  id: string;
  state: string;
  how: string;
  asked_twice: boolean;
  client: { id: string; name: string };
  family: { id: string; name: string } | null;
  said: string[];
  case_id: string | null;
};
/** The agency's facts, already in words: the page formats none of them. */
export type DeskFacts = { rate_card: string[]; office_hours: string; areas: string[] };
/** Who reads a typed message and who words a reply. Two words each, and
 *  nothing about which company or which model. */
export type Reading = { reader: "model" | "keywords"; writer: "model" | "fixed" };
export type Me = {
  agency: string;
  clock_scale: number;
  now: string;
  /** What a visitor is told before writing as an applicant: that the answers
   *  are compared with a checklist, and by what (spec 009, rule 51). */
  applicant_notice?: string;
} & Reading;

/** One of the owner's rules (spec 013). Every sentence about it is the API's. */
export type RuleValue = number | null | number[] | Record<string, number | boolean | null>;
export type Rule = {
  name: string;
  title: string;
  value: RuleValue;
  /** The value it had before anybody changed it. */
  unchanged: RuleValue;
  /** The value as a person reads it: "3, then 5, then 10". */
  shown: string;
  may_be: string;
  does: string;
  takes_effect: string;
  /** For a rule that is an hour: every hour each part of it may be, in words. */
  choices?: Record<string, { value: number; words: string }[]> | null;
};
export type RuleBook = { version: number; rules: Rule[] };
export type RuleChange = {
  version: number;
  at: string;
  reason: string;
  changes: Record<string, { old: RuleValue; new: RuleValue; was: string; now: string }>;
};

/** A refusal from the API, in words meant for the visitor. */
export class ApiError extends Error {
  /** The same words, one sentence for each thing that was wrong. */
  problems: string[];
  constructor(
    public status: number,
    words: string | string[],
  ) {
    const problems = typeof words === "string" ? [words] : words;
    super(problems.join(" "));
    this.problems = problems;
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { credentials: "same-origin", ...init });
  } catch {
    throw new ApiError(0, "Could not reach Kinshift. Check your connection and try again.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    // The API writes its refusals (4xx) for the visitor. A failure on its own
    // side (5xx) carries nothing worth showing.
    // It gives one sentence, or a list of them. A list of anything else is
    // the framework's and was not written for a person.
    const detail: unknown = response.status < 500 ? body?.detail : null;
    const written = typeof detail === "string" || (Array.isArray(detail) && detail.length > 0 && detail.every((one) => typeof one === "string"));
    throw new ApiError(response.status, written ? (detail as string | string[]) : "Something went wrong on our side. Try again.");
  }
  return response.json() as Promise<T>;
}

const send = (method: "POST" | "PUT") => <T>(path: string, body?: unknown) =>
  call<T>(path, {
    method,
    headers: body ? { "content-type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });

const post = send("POST");
const put = send("PUT");

export const api = {
  startSandbox: () => post<{ tenant_id: string }>("/api/sandbox"),
  me: () => call<Me>("/api/me"),
  /** Open to anyone: the landing page asks before a sandbox exists. */
  reading: () => call<Reading>("/api/reading"),
  shifts: () => call<Shift[]>("/api/shifts"),
  people: (role: "caregiver" | "family" | "enquirer" | "applicant") => call<Person[]>(`/api/people?role=${role}`),
  messages: (personId: string) => call<Message[]>(`/api/chat/messages?person_id=${personId}`),
  say: (personId: string, text: string) =>
    post<{ message_id: number | null }>("/api/chat/messages", {
      person_id: personId,
      text,
      client_message_id: crypto.randomUUID(),
    }),
  timeline: () => call<TimelineEvent[]>("/api/timeline"),
  cancel: () => post<{ shift_id: string }>("/api/demo/cancel"),
  noShow: () => post<{ shift_id: string }>("/api/demo/no-show"),
  play: () => post<{ shift_id: string }>("/api/demo/play"),
  hardCase: () => post<{ shift_id: string }>("/api/demo/hard-case"),

  // The owner's console (spec 004). An action answers with the case as it left it.
  cases: (state: "open" | "closed") => call<Case[]>(`/api/cases?state=${state}`),
  oneCase: (caseId: string) => call<CaseInFull>(`/api/cases/${caseId}`),
  act: (caseId: string, action: string, body?: { caregiver_id: string }) =>
    post<Case>(`/api/cases/${caseId}/${action}`, body),
  chat: (personId: string) => call<ChatState>(`/api/chats/${personId}`),
  takeOver: (personId: string) => post<{ case_id: string }>(`/api/chats/${personId}/take-over`),
  // The front desk (spec 005).
  newFamily: () => post<{ id: string; name: string }>("/api/front-desk/visitors"),
  deskFacts: () => call<DeskFacts>("/api/front-desk/facts"),
  enquiries: (state: "open" | "closed") => call<Enquiry[]>(`/api/enquiries?state=${state}`),
  oneEnquiry: (enquiryId: string) => call<EnquiryInFull>(`/api/enquiries/${enquiryId}`),
  closeEnquiry: (enquiryId: string, outcome: string) => post<Enquiry>(`/api/enquiries/${enquiryId}/${outcome}`),
  demoEnquiry: () => post<{ person_id: string; name: string }>("/api/demo/enquiry"),
  // The recruiter (specs 008 and 009).
  newApplicant: () => post<{ id: string; name: string }>("/api/recruiter/applicants"),
  applications: () => call<Application[]>("/api/applications"),
  oneApplication: (applicationId: string) => call<ApplicationInFull>(`/api/applications/${applicationId}`),
  decide: (applicationId: string, action: string) =>
    post<Application>(`/api/applications/${applicationId}/${action.replaceAll("_", "-")}`),
  // The care coordinator (specs 010 and 011).
  reports: () => call<Report[]>("/api/reports"),
  oneReport: (reportId: string) => call<ReportInFull>(`/api/reports/${reportId}`),
  weeklyQuestions: () => call<Weekly[]>("/api/weekly-questions"),
  demoCareProblem: () => post<{ shift_id: string; caregiver: string }>("/api/demo/care-problem"),
  demoWeeklyQuestion: () => post<Weekly>("/api/demo/weekly-question"),
  // The owner's rules (spec 013). A change names the version it was made from.
  rules: () => call<RuleBook>("/api/rules"),
  rulesHistory: () => call<RuleChange[]>("/api/rules/history"),
  changeRules: (version: number, rules: Record<string, unknown>) => put<RuleBook>("/api/rules", { version, rules }),
  /** `clientMessageId` is made up once per message, so a retry is saved once. */
  write: (personId: string, text: string, clientMessageId: string) =>
    post<{ duplicate: boolean }>(`/api/chats/${personId}/messages`, { text, client_message_id: clientMessageId }),
};
