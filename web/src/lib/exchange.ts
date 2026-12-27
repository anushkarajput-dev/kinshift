// "How a shift gets refilled", as data: one real exchange, a lane for each
// person in it. The people are invented. What Kinshift says is what its
// templates say, and a test reads them to check.

import type { Rings } from "./story";
import type { Tone } from "./timeline";

export const FAMILY = "Mrs Gupta";

export type Lane = { id: string; name: string; what: string; language: "hinglish" | "english" | "hindi" };

export const LANES: Lane[] = [
  { id: "savita", name: "Savita H.", what: "Booked for the shift", language: "hinglish" },
  { id: "umesh", name: "Umesh Z.", what: "Has worked with this client", language: "hinglish" },
  { id: "seema", name: "Seema F.", what: "Same area", language: "hindi" },
  { id: "naresh", name: "Naresh Z.", what: "Neighbouring area", language: "english" },
  { id: "family", name: "Mrs Gupta’s family", what: "Waiting for someone", language: "hinglish" },
];

export const STEPS: { what: string; detail: string }[] = [
  { what: "A caregiver says she cannot come.", detail: "Her message is read, and the shift opens up." },
  { what: "Kinshift works out who to ask.", detail: "Free that day, the right skills, close by. Three people first, each in their own language." },
  { what: "The first yes is confirmed.", detail: "Exactly one, even when two replies land together. The rest are told it is filled." },
  { what: "The family hears who is coming.", detail: "If nobody says yes in time, the owner gets the case with the reason." },
];

/** What has happened by each stop of the slider. `step` is the one it is in;
 *  before the first message, none (-1). */
export const MOMENTS: { time: string; step: number; rings: Rings; caregiver: string; label: string; tone: Tone }[] = [
  { time: "8:39 pm", step: -1, rings: "linked", caregiver: "Savita H.", label: "Booked", tone: "neutral" },
  { time: "8:40 pm", step: 0, rings: "linked", caregiver: "Savita H.", label: "Booked", tone: "neutral" },
  { time: "8:40 pm", step: 0, rings: "open", caregiver: "Savita H.", label: "Needs cover", tone: "warning" },
  { time: "8:41 pm", step: 1, rings: "looking", caregiver: "Savita H.", label: "Asking caregivers", tone: "warning" },
  { time: "8:46 pm", step: 2, rings: "looking", caregiver: "Umesh Z.", label: "Asking caregivers", tone: "warning" },
  { time: "8:46 pm", step: 2, rings: "linked", caregiver: "Umesh Z.", label: "Confirmed", tone: "success" },
  { time: "8:47 pm", step: 3, rings: "linked", caregiver: "Umesh Z.", label: "Confirmed", tone: "success" },
];
export const LAST = MOMENTS.length - 1;

export type Said = {
  lane: string;
  /** The stop of the slider at which it is said. */
  at: number;
  from: "them" | "kinshift";
  text: string;
  /** Which of the system's templates it is. */
  template?: string;
};

export const SAID: Said[] = [
  { lane: "savita", at: 1, from: "them", text: "Kal nahi aa paungi" },
  { lane: "savita", at: 2, from: "kinshift", template: "cancel_acknowledged", text: "Theek hai Savita H. ji, 24 Dec, 8:00 am ki shift se aapka naam hata diya hai." },
  { lane: "umesh", at: 3, from: "kinshift", template: "offer", text: "Namaste Umesh Z. ji, 24 Dec, 8:00 am se ek day shift khaali hai (Mrs Gupta, DLF Phase 2). Kya aap aa sakte hain? Haan ya Na likh dijiye." },
  { lane: "seema", at: 3, from: "kinshift", template: "offer", text: "नमस्ते Seema F. जी, 24 Dec, 8:00 am से एक day शिफ्ट खाली है (Mrs Gupta, DLF Phase 2)। क्या आप आ सकते हैं? हाँ या ना लिख दीजिए।" },
  { lane: "naresh", at: 3, from: "kinshift", template: "offer", text: "Hello Naresh Z., a day shift starting 24 Dec, 8:00 am needs cover (Mrs Gupta, DLF Phase 2). Can you take it? Please reply Yes or No." },
  { lane: "umesh", at: 4, from: "them", text: "Haan ji" },
  { lane: "naresh", at: 4, from: "them", text: "Yes" },
  { lane: "umesh", at: 5, from: "kinshift", template: "confirmed", text: "Dhanyavaad Umesh Z. ji. 24 Dec, 8:00 am ki shift aapki hai: Mrs Gupta, DLF Phase 2." },
  { lane: "seema", at: 5, from: "kinshift", template: "filled", text: "धन्यवाद, 24 Dec, 8:00 am की शिफ्ट अब भर गई है।" },
  { lane: "naresh", at: 5, from: "kinshift", template: "filled", text: "Thank you, the shift starting 24 Dec, 8:00 am has now been filled." },
  { lane: "family", at: 6, from: "kinshift", template: "family_replacement", text: "Namaste, 24 Dec, 8:00 am ki shift ke liye ab Umesh Z. ji aa rahe hain." },
];
