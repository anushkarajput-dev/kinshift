# Design rules: read before any UI work

Status: **direction 1, "Cupertino", 23 Dec 2026.** Replaces the lime and
hairline system approved 19 Dec 2026. The owner asked for the UI to be taken
as far as it can go, with motion; the changes to the old rules are marked
"(23 Dec)" and "(24 Dec)" and are hers to veto. Where this file pins a decision, it wins
over any tool's or skill's defaults.

## Brief

- **Users.** A recruiter or engineer who opens the link once, on a laptop or a
  phone, for about a minute. Later, an agency owner who keeps it open all day.
- **Feeling.** (23 Dec) A big consumer brand from the good years of the web:
  large type, one confident colour, a real object in the middle of the page,
  and working screens that behave like a good phone app. Plain over clever.
- **Never.** A generic SaaS landing page, a slide deck, or a chatbot demo.
- **Priority per screen.** Landing: get the visitor into the chat thread,
  answering as a caregiver. Sandbox: make
  it obvious what just happened to the shift, and why. Console: show what is
  waiting for the owner, and let them settle the first thing in one press.
  Enquiries: show where each new family stands and what the front desk has
  learned, so the owner can pick up the callback without reading the chat.
  Applicants (28 Dec): show what each person said, in their own words, so the
  owner can decide; never suggest a decision. Care (28 Dec): show what was
  said after a visit and what the family was told; settle nothing here.
  Rules (28 Dec): show how each rule stands, and change one without having to
  remember what it may be or when it counts.
- **References.** `references/*.png` (not in git). Take layout, spacing and
  type discipline; never copy identity, copy or logos.

## The idea: two linked rings (23 Dec)

The mark is two linked rings: a family and the caregiver who comes to them,
joined by a shift. The whole product is that link breaking and being made
again, so the mark is also the one picture used everywhere:

- **Green ring:** the family. It never moves.
- **Marigold ring:** the caregiver. It leaves when a shift is cancelled, turns
  as a dashed outline while Kinshift is asking, and links again when someone
  is confirmed. If nobody can come it stays apart, in the danger colour.
- `Pair.tsx` draws it large, with the two people's initials inside. It is on
  the phone's lock screen, in "How a shift gets refilled", at the top of the
  sandbox, and on a case. It always shows a real status; the words beside it
  say the same thing, so nothing depends on seeing it.

## Five decisions (made; do not re-decide per component)

1. **Type.** The device's system font for everything (the owner's choice:
   San Francisco on Apple devices, the native face elsewhere), used the way
   iOS uses it: (23 Dec) one large bold title per screen region, then a clear
   drop to 16px rows and 14px detail. Titles are weight 700 at -0.025em, other
   headings 600 at -0.015em, body 400 at 0. `tabular-nums` wherever digits
   line up or change. No web fonts are loaded.
2. **Colour.** (23 Dec: lime is gone. Lime on near-black is now the stock look
   of a developer tool.) White and a barely green grey, ink, one green, and
   marigold for the person who steps in. Flat fills. No gradients, except on
   the metal frames of the phone and the tablet, which are pictures of real
   objects. (24 Dec: the slider's track is one CSS gradient with a hard stop,
   two flat colours meeting at the knob. Nothing blends.)

   | Token | Light | Dark | Used for |
   |---|---|---|---|
   | `--page` | `#FFFFFF` | `#0B0D0B` | the landing page |
   | `--background` | `#F2F4F1` | `#0B0D0B` | working screens, bands |
   | `--surface` | `#FFFFFF` | `#191C19` | grouped lists, chat, inputs |
   | `--foreground` | `#131613` | `#F1F4F0` | text |
   | `--muted-foreground` | `#5A6059` | `#A1A79F` | reasons, times, hints |
   | `--border` | `#DCE0DA` | `#2D312C` | hairlines |
   | `--bubble` | `#E6E9E4` | `#2A2E29` | their bubbles, quiet fills |
   | `--accent` | `#12803A` | `#30D158` | the primary button, own bubbles, the selected row, the family's ring |
   | `--accent-foreground` | `#FFFFFF` | `#04210E` | text on the accent |
   | `--accent-text` | `#0F7434` | `#45DC6B` | links, focus ring |
   | `--marigold` | `#FFB81C` | `#FFC340` | the caregiver's ring, never text |
   | `--flash` | `#FFF0C7` | `#3A3012` | behind a row that has just changed |
   | `--deep` | `#0A3A20` | `#08301A` | the lock screen, the closing band |
   | `--deep-foreground` | `#EDF7EE` | `#EDF7EE` | text on deep |
   | `--deep-muted` | `#A9CDB3` | `#A9CDB3` | second text on deep |
   | `--deep-line` | `#1F5A38` | `#1C5232` | hairlines on deep |
   | `--ring-bright` | `#30D158` | `#30D158` | the family's ring on deep and on black |
   | `--thumb` | `#FFFFFF` | `#4A5049` | the selected tab |
   | `--avatar` | `#666D65` | `#5C625B` | behind white initials |
   | `--daylight` | `#F2F4F1` | `#191C19` | the day strip, six in the morning to eight at night |
   | `--night` | `#E1E5DF` | `#0B0D0B` | the day strip, the night: darker than day in both themes |
   | `--knob` | `#FFFFFF` | `#F1F4F0` | the slider's knob |
   | `--device`, `--metal` | in `globals.css` | | the body and frame of the phone and the tablet, nowhere else |
   | `--success` | `#0F7434` | `#45DC6B` | confirmed, booked |
   | `--danger` | `#BF271B` | `#FF7A6C` | with the owner, errors |
   | `--warning` | `#855500` | `#FFB84A` | searching, waiting |
   | `--scrim` | `#0C0F0C` | `#000000` | behind a dialog, at half strength |

   Text contrast at least 4.5:1, checked with a script, not by eye. State is
   never shown by colour alone: a status is a word, with a small square marker
   beside it. A state that needs nothing from anyone (Booked, Caregiver
   arrived) is muted, so the coloured words are the ones to look at (23 Dec:
   eight green "Caregiver arrived" labels hid the one shift that mattered).
3. **Layout.** Landing at most 88rem wide (`max-w-landing`). (24 Dec: it was
   1120px with the phone under the headline, and on a laptop the phone, the
   whole point of the page, began below the fold.) From 1024px the first
   screen is three columns: the first half of the headline, the phone, the
   second half. The button and what it does are on the left, what happened is
   on the right, and all of the demo is seen without scrolling at 1280x800.
   Below 1024px they stack: headline, button, phone. Working screens fill the window like an iPad app:
   a list on the left, the thing itself in the middle, the chat on the right,
   divided by hairlines, not boxed. Gutters 16 / 24 / 32px (phone / tablet /
   desktop). Phone first: checked at 390, 1280 and 1440. On a phone the middle
   column comes first where it answers the screen's question, and only the
   chat scrolls inside the page. A component that sits beside others takes its
   shape from its own width (a container query), not the window's.
4. **Density.** Landing: roomy. Working screens: rows at least 44px, body
   14px, row titles 16px. Never mixed on one screen.
5. **Words.** Plain sentences, sentence case. A headline says what it is and
   who it is for in under eight words. A button is a verb naming the result.
   Errors say what happened and what to do. Banned: unlock, supercharge,
   seamless, elevate, empower, effortless, all-in-one, AI-powered, "in
   seconds", "not just X, it's Y". The page never talks about its own stack,
   except one honest line on how a message is read: by keyword matching, or
   by a language model run by another company. No provider and no model is
   ever named.

## Scales (pick only from these)

- **Spacing:** 4, 8, 12, 16, 24, 32, 48, 64, 96, 128px. The gap between groups
  is always larger than the gap inside a group.
- **Type:** 12, 14, 16, 18, 20, 24, 30, 36, 48, 60px, set in rem. Body 16px
  (14px on working screens), line-height 1.5; headings 1.1 to 1.3. The landing
  headline is the one size off the scale (`.headline` in `globals.css`, it
  follows the window). Weights 400, 500, 600, 700. Line length at most 65ch. Inputs
  16px.
- **Radius:** 10px small controls, 16px grouped lists, 28px landing tiles,
  20px bubbles, and pills for buttons, fields and tabs. (23 Dec)
- **Shadow:** (23 Dec) three, each for a thing that really is above the page:
  `thumb` under the selected tab and the slider's knob, `lift` under a dialog,
  and the one under the phone and the tablet.
  Nothing else has one. Lists and tiles separate by a background shift.

## Motion (23 Dec)

**The rule: motion reports a change.** Something arrived, moved, was settled,
or is still being waited for. Nothing moves because it was scrolled past, and
nothing loops once the wait is over. A visitor should be able to say what each
movement meant.

- **Two curves, four lengths,** all tokens in `globals.css`. `--ease-spring`
  (a computed spring with one small overshoot) for things with weight: bubbles,
  rings, the phone. `--ease-glide` (no overshoot) for layout: rows, tabs,
  sheets. 120ms press, 240ms small, 480ms move, 800ms scene.
- **The moments, all of them:**
  1. Landing headline: the two halves arrive as two messages, the second a
     beat after the first. (24 Dec) With the phone between them they come out
     from behind it, one to each side. Once, on load.
     **One animation at every width:** only its distances change at a
     breakpoint. A second name past a breakpoint plays it again whenever a
     tablet is turned, and the headline vanished for a second.
  2. The phone: its lock screen clock is India's real time. When the visitor
     cancels the shift the rings part and the clock starts to race, because
     the sandbox runs an hour in a minute. The real message drops in as a
     notification, the phone shakes once, then opens to the thread.
  3. A sent bubble rises from the composer; a received one grows from its
     tail. Three dots show only while an answer is really awaited.
  4. The black island at the top of the phone says what the search is doing
     and opens once, when it is settled.
  5. (24 Dec) "How a shift gets refilled": eight minutes of messages play
     once, when the section is first seen, in the order they were sent. After
     that the time is the visitor's to drag. (Before: a picture that changed
     as four steps scrolled past, 2,700px of mostly empty page that read like
     a slide deck.) Pause is always there, and with reduced motion it does not
     play: it opens at the end.
  6. The rings: part, turn, link.
  7. A new row opens its own space and slides in; a changed row is lit in
     `--flash` for a second; a changed word rolls over.
  8. The agency's clock ticks at its real speed, digit by digit.
  9. The selected row's fill glides from the old row to the new one; the
     selected tab glides between screens.
  10. A settled case travels from Waiting for you to Settled.
  11. A dialog springs up from slightly below; on a phone it is a sheet.
  12. Buttons give a little under the press.
  13. (24 Dec) The day strip slides towards now at the agency's speed, an hour
      a minute. When a shift's hour comes, its rings cross the line and join
      the ones under way.
  14. (28 Dec) On the rules screen, a ring arrives for each caregiver a wave
      will ask, as the number is typed, and the waves on the search's line
      slide to where the typed wait puts them.
- **Rows that were already there never animate in.** A list animates arrivals
  only after its first load has settled (`useSettled`). `data-live=""` is
  never typed onto a list: a test in `tokens.test.ts` checks. (Opening the
  sandbox on a settled shift lit seven rows at once.)
- **Light only what somebody did.** `--flash` goes behind an answer or a new
  step, not behind every row that changed as a consequence, and never on the
  page itself: a whole lit list points at nothing.
- **A journey runs only when something travels.** `startTransition` is used
  for a case or an enquiry that really moves from one list to the other. An
  ordinary reload sets state plainly, or the whole page fades for no reason.
- **A thing that travels does one thing.** While a journey runs, the row's own
  arrival is off.
- **No animation library.** Springs are CSS `linear()` curves, arrivals are
  `@starting-style`, journeys between lists and pages are React's
  `<ViewTransition>`. A browser without one of these shows the end state.
- **With `prefers-reduced-motion`, nothing moves at all:** states still change,
  at once. The clock still tells the time, without rolling.

## Components and states

- Components live in `web/src/components`. Menus, dialogs and custom selects
  are never hand-built.
- **Dialogs (added with the console, 22 Dec 2026).** `Dialog.tsx` is the Radix
  dialog primitive (the `radix-ui` package) wrapped the way shadcn/ui wraps it,
  and styled only with this file's tokens. shadcn's own installer is not run:
  it writes its own palette and radii into `globals.css`, which this file
  forbids. Radix supplies what must not be hand-built: the focus trap, Escape
  and the page behind made inert. Focus returning to the button that opened
  the dialog is done in `Dialog.tsx`: Radix returns it to its own trigger
  part, and these dialogs are opened by the case's action buttons instead. A
  dialog is a `--surface` panel, 28px radius, the `lift` shadow, at most 48ch
  wide, over `--scrim` at half strength; on a phone it is a sheet at the bottom
  of the screen (23 Dec). It has a title that says
  what will happen, one sentence on the consequence, then the action that does
  it and a way out, left-aligned in that order. A dialog is used only when an
  action needs a choice (who to assign) or cannot be taken back (closing a
  shift unfilled). Everything else acts on one press.
- One filled (accent) button per screen. A dialog counts as its own screen: it
  has its one filled button, and the page's is behind the scrim. On the
  console the filled button is the first action the API allows for the
  selected case; with nothing selected it is the demo button. The round send
  button belongs to the chat, as on a phone, and is not counted (23 Dec).
  Secondary buttons are filled with `--bubble`, tertiary are text. All are
  pills, 36 and 44px, and 52px on the landing page. While waiting, a button
  keeps its width, says what it is doing ("Starting…") and sets `aria-busy`.
- Every control has default, hover, focus-visible (2px ring in `--accent-text`,
  2px offset; on `--deep` it is `--ring-bright`, 24 Dec), active and disabled. Touch targets at least 44px on the phone.
- Labels sit above inputs and stay visible. The one exception is a chat's
  message field (23 Dec): it says "Message" inside, as on every phone, and has
  a real label for a screen reader.
- **The phone.** On the landing page the thread sits in a phone, so it reads as
  a text conversation at a glance (owner's request, 19 Dec 2026). (23 Dec) It
  is drawn as a real one: a metal frame, side buttons, the black island, a
  status bar, a lock screen. This lifts the old ban on a status bar, with one
  condition: **the time on it is true.** India's own time before the demo, the
  sandbox's clock during it. Signal and battery are drawn full and mean
  nothing. The phone is the one place off the spacing and radius scales; its
  sizes live in `.device` in `globals.css` and nowhere else.
- **The tablet.** (24 Dec) The landing page's closing band shows the working
  screens on a tablet. They are the real components (`Showcase.tsx`) given one
  invented evening (`showcase.ts`), never screenshots: a screenshot is out of
  date after the next change and is wrong in the other theme. Pointing at a
  screen's name, or reaching it with the keyboard, puts that screen on the
  tablet; pressing the name or the tablet opens it. What is on the tablet
  cannot be used (`inert`) and is hidden from a screen reader, which has the
  three names. Like the phone, its sizes live in `.tablet` and nowhere else.
- **Pointing means a mouse that moved.** (24 Dec) When a page scrolls under a
  mouse at rest the browser says the mouse entered whatever is now below it.
  Anything that changes on pointing listens for movement, not for entering.
  (Found by a browser test: tabbing to one screen's name put another on the
  tablet, because the mouse had been left on it.)
- **The day strip.** (24 Dec) Across the top of the sandbox: the next day of
  the agency, with now as a green line, the nights darker, and every shift as
  a small pair of rings at the hour it starts. Shifts under way are on the
  left of the line. Quiet shifts are grey; only one in trouble, and the one in
  the middle of the screen, are in colour. While a search runs a dashed line
  says when it gives up. It is a picture (`aria-hidden`): the list of shifts
  says the same in words. It shows when shifts start and not how long they
  are, because the API's list has no end time, and it does not guess one.
- **The exchange.** (24 Dec) "How a shift gets refilled" is one lane for each
  person, with the four steps down the left side. From 1280px the lanes are
  side by side; below that each step names who is speaking. A message not yet
  sent is an empty outline of its real size, so nothing jumps when it comes.
  The slider is a native range input: arrow keys, Home and End work, and it
  says the time and the step. Every sentence of Kinshift's is one of the
  system's own templates, and a unit test compares them with the Python.
- **Bubbles.** The other side's on the left filled with `--bubble`, the
  visitor's own on the right filled with `--accent`. 20px rounded, with a real
  tail on the last bubble of a run (23 Dec), at most 80% of the thread's width,
  16px text. One centred muted line at the top gives the sandbox day and time.
  Under the visitor's last message: Delivered, once the API has saved it.
  One-tap replies are a strip under the composer, like a keyboard's
  suggestions. The newest message is kept in view. The thread is a real
  conversation: it never shows a message the system did not send or receive.
- **The one primary button stays outside the phone**, under the headline.
  Pressing it brings the phone into view where it is not in view already.
  While the visitor is expected to answer in the phone, the button outside is
  a secondary one (24 Dec).
- **Chat columns** on the working screens are built like Messages (23 Dec): the
  person's initials and name at the top, and the name is the control that
  changes who it is.
- **Console chat.** The owner reads someone else's conversation, so there are
  three writers, told apart by words first: each run of messages is headed by
  who wrote it (the person's name, "Kinshift", or "You"). The person is on the
  left in `--bubble`. The agency's side is on the right: Kinshift's messages
  in `--bubble`, the owner's own in `--accent`. A message that arrived while
  the owner holds the chat says "Waiting for you" under it, until the owner
  writes after it; once the chat is handed back it says "Kinshift did not
  answer this". Only the last of a run says it.
- **Case rows.** A case in the inbox is one button the full width of its
  list: what kind it is (a word with a small square marker), who or which
  shift, the reason, and how long ago on the agency's clock. The selected row
  is filled with `--accent` and all of its text is `--accent-foreground`.
- **Screen tabs.** The sandbox, the console, enquiries, applicants and care
  name each other in one segmented control, in that order (23 Dec; five since
  28 Dec, when "Owner’s console" became "Console" so that all five fit a
  phone). The screen you are on is the raised tab. There is no second marker.
  44px tall on a phone. **Rules is not a tab** (28 Dec): it belongs to the
  agency and not to the day's work, so it is beside the agency's name. Open,
  it is raised like a tab, and no tab is.
- **Enquiry rows.** An enquiry in a list is one button the full width of its
  list, built like a case row: its stage (a word with a small square marker),
  how long ago, the family, and what is known so far in one line. A closed
  one shows how it ended instead of its stage. The selected row is filled
  with `--accent`.
- **An enquiry on screen.** The stage, then the facts as a two-column list in
  the order the front desk asks for them (care, area, starts, for, caregiver),
  then the price and the callback. A detail not yet known says "Not known
  yet" in muted text, so the list never changes length while an enquiry
  fills in; a detail that has just been learned is lit once (23 Dec). The
  price is shown as the rate card's own line, with the words
  "from the rate card" after it: the screen never formats a price itself.
  When the owner has it, the first row is "Reason" with the API's reason.
- **"Yet" is a promise.** Say "not known yet" only while something may
  still arrive. Once a thing is closed, drop the word: "Not known". (Added
  23 Dec 2026: a closed enquiry said "Not booked yet".)
- **An error sits beside the control that caused it.** A panel with two
  controls far apart (the sandbox chat: adding a family at the top, sending
  a message at the bottom) keeps one error line under each, not one for the
  panel. (Added 23 Dec 2026: on a phone the refusal to add a sixth family
  appeared a full screen below the button that was pressed.)
- **The filled button on the enquiries screen** is the first action the API
  lists for the selected enquiry; with none selected, or once it is closed,
  it is the demo button. Closing cannot be taken back, so both closing
  actions ask first, in a dialog.
- **A mark has no weight (28 Dec).** The applicants screen never shows a total,
  a percentage, a rank or a count of what was found, never sorts or filters by
  one, and gives none a colour: "Found" and "No words found" are the same
  muted type. How the marks were made is said above them, not after, because
  keyword matching is often wrong. A quote is a button that lights its words
  in the message it came from: read out of its message it can mean the
  opposite. A question nobody answered has no checklist under it.
- **The applicants screen recommends nothing (28 Dec).** Shortlist and Close
  are both secondary, side by side, in the API's order. With somebody open the
  screen has no filled button at all; with nobody open it is "Write as a new
  applicant". Closing asks first. So does shortlisting while the interview is
  going, because it stops the interview; after it, one press.
- **Lists of applicants (28 Dec)** are one per stage, and the heading is the
  stage, so a row does not repeat it. All of them are above the person they
  open, on a phone too.
- **What somebody wrote about a visit gets nothing added (28 Dec).** No
  summary, category, severity, icon or colour, on the row or on the page: a
  report passed to the owner looks like any other. It is quoted whole, in
  bubbles under the writer's name (`Wrote.tsx`), and comes before the
  questions it answers.
- **The care screen is a record, not an inbox (28 Dec).** Nothing on a visit
  can be pressed but the link to its case on the console. The right column is
  the weekly questions, not a chat. The filled button is the demo button, and
  only while no visit is open.
- **The rules screen words nothing about a rule (28 Dec).** What it does, what
  it may be, how it reads, when a change takes effect and every refusal are
  the API's sentences. Nothing typed is judged by the page: it is sent, and
  the answer is shown under the field. A number field is plain text with the
  phone's number keys, because a number input drops what it cannot read, and
  what was typed must stay. A rule this page has no form for is shown, and
  says it cannot be changed here.
- **One rule is saved at a time (28 Dec),** and the filled button is Save. A
  change not saved is kept while another rule is looked at, and its row says
  "Not saved". If the rules were changed somewhere else first, the page shows
  the rule as it is now above what was typed, and does not choose between
  them.
- **"None" is a choice, never a blank (28 Dec).** No limit, or no line on the
  rate card, is picked or pressed. A field left empty is refused.
- **On a phone a thing that is changed opens as a sheet (28 Dec),** over the
  list it came from, on the page's own background. It opens on Close and not
  on a field, so the keyboard does not cover it; closing it goes back to its
  row and loses nothing. A thing that is only read opens in the page.
- **A picture of numbers follows what is typed as soon as it can be drawn
  (28 Dec),** and until then shows what is saved. It is hidden beside a
  refusal, where it would argue with the sentence.
- **A page never says when something will happen unless that is certain
  (28 Dec).** "The family is told at 5:13 am" was wrong: quiet hours move it.
  Say what has happened.
- **A count over a list starts at two (28 Dec).** "1, newest first" says
  nothing.
- **A scrolling box is positioned** (`relative`). A visually hidden label
  inside it (`sr-only`) is taken out of the flow, and only a positioned box
  holds it; otherwise it sits far below the panel and the whole page scrolls.
  (Added 22 Dec 2026: a long chat in the console made the page scroll by the
  length of the chat. A test in `tokens.test.ts` checks every scrolling box.)
- **A caution sits beside the field it is about, in foreground text.** Muted
  text is for reasons, times and hints. A line that asks the visitor not to
  type something is none of those: it is foreground, and it is next to the
  field, not in a footer. (Added 23 Dec 2026, with the model reader.)
- **A draft that was not sent never looks like a message.** On the timeline
  it is muted and begins "Not sent:". Only what was said is shown as a plain
  quote. (Added 23 Dec 2026.)
- The product never links to its source code or names its stack.
- No icons apart from the logo mark, and the few glyphs a phone needs to be a
  phone: signal, battery, the back arrow, the send arrow, and the small arrow
  beside a name that can be changed (23 Dec). No emoji as icons, ever.
- **What is open stays open.** Pressing the selected row again changes
  nothing. (It used to empty the middle of the screen until another row was
  pressed.)
- **Long lists start short on a phone.** Steps show the newest eight and a
  button, "Show all {n} steps", because the page itself scrolls and the chat
  is below them.
- **Line breaks are styled, never typed.** Names stay in one piece with
  `whitespace-nowrap` or `inline-block`; a special space in the text changes
  what is copied, searched and tested.
- Every list ships four states: empty (a sentence saying why, and what fills
  it), loading (grey rows of the real height, so nothing jumps), error (what
  happened, what to do, typed text kept), and long content (a long name, a
  long Hindi message, forty timeline rows).

## Real words (written before layout)

- **Headline:** Cancelled shifts, refilled over chat.
- **Under it:** Kinshift messages the caregivers who are free and suitable,
  confirms exactly one, and tells the family who is coming.
- **Under the button:** Try it on a made-up agency. You answer as a caregiver.
- **On the lock screen:** the day and date, the time, and: No messages yet.
  When a shift needs cover, Kinshift writes here.
- **In the island:** Asking. Then once: Shift confirmed / Shift filled / With
  the owner, and which shift.
- **Beside the phone, on the right:** Meanwhile, at the agency. Under it the
  sandbox's real steps, as on the sandbox screen.
- **Primary button:** Cancel the next shift
- **Beside the phone, before it starts:** A caregiver’s phone. A caregiver is
  booked for the next shift. Cancel for them, then answer as the person
  Kinshift asks to step in.
  (Not "tonight": the next shift is whatever comes next on the sandbox clock.)
- **Beside the phone, once started:** You are {name}, a caregiver. This is
  your phone. Kinshift has just asked you to cover a shift. Answer in Hindi,
  English or a mix. In the message field: Reply as {name}
- **Beside the phone, once settled:** The shift is yours. The family was
  told: “{the real message}”. Or: {name} answered first and has the shift.
  Or: Nobody took it in time, so the owner was told. Then: See every step
- **How a shift gets refilled, the four steps:** A caregiver says she cannot
  come. Kinshift works out who to ask. The first yes is confirmed. The family
  hears who is coming. The messages beside them use invented people and the
  system's own sentences, and nobody in it is said to be real. (24 Dec) Under
  the second step: Free that day, the right skills, close by. Three people
  first, each in their own language. The button: Pause, Play, Play again.
- **The day strip (24 Dec):** Under way. None under way. Asking until {time}.
- **Closing band:** Now see the agency’s side. Sandbox: What just happened to
  each shift, and why. Console: What is waiting for the owner, settled
  in one press. Enquiries: Where each new family stands, and what the front
  desk has learned.
- **Beside the thread:** Everyone here is invented. An hour passes in a
  minute. Then how a message is read, which the server says (`/api/reading`),
  never the page. With keywords, in the same muted line: Messages are read
  by keyword matching for now; a language model comes later. With a model,
  as its own line in foreground text: What you type is read by a language
  model run by another company. Do not type real names, phone numbers or
  addresses. Until the server has answered, neither.
- **Sandbox, how a message is read:** with keywords, the footer line as
  before: Everyone here is invented, and so are the prices. Messages are read
  by keyword matching for now; a language model comes later. With a model
  the footer keeps its first sentence, and the line about the model sits
  under the message field in the chat panel, in foreground text.
- **Timeline, a reply a model worded (titles; the reason under each is the
  API's own sentence):** Reply worded by a model. Model’s draft refused.
  Reply not worded by a model. Model calls used up. Under a refused draft,
  in muted text: Not sent: “{the draft}”.
- **Beside the phone, before the first message arrives:** Asking the
  caregivers who are free… An hour passes in a minute here. Watch the clock.
- **Sandbox, the shift in the middle (one sentence per status):** {client}’s
  shift needs cover. Asking who can cover {client}’s shift. {name} has
  {client}’s shift. {client}’s shift is with the owner. Nobody could be found
  for {client}’s shift. Under it, when: {day and time}; while asking: Asking
  until {time}. Before anything has happened: {agency}, then: {n} shifts under
  way or coming up. Cancel one and watch it get refilled.
- **Sandbox, who was asked:** Asked. Said yes. Said no. Said yes, with a
  condition. Did not answer. No longer needed.
- **Sandbox empty timeline:** Nothing has happened yet. Press “A caregiver
  cancels” and each step appears here with its reason.
- **No sandbox:** You have no sandbox yet. A sandbox is a made-up agency of
  your own, with invented caregivers, families and shifts. It lasts two hours,
  and an hour passes in a minute. Button: Start a new sandbox.
- **Expired sandbox:** This sandbox has ended. They last two hours. Start a
  new one to carry on.
- **Console, panel titles:** Waiting for you. Case. Chat. Settled.
- **Console, kinds of case:** Shift not filled. Yes, with a condition. Chat
  needs you.
- **Console, case headlines:** Nobody has taken {client}'s shift. {name} said
  yes, with a condition. {name}'s chat needs you.
- **Console, actions (each names its result):** Assign someone. Search again.
  Close without a caregiver. Accept the condition. Turn it down. Take over
  the chat. Write to {name}. Hand back to Kinshift (while the owner holds the
  chat) or Mark as done (otherwise).
- **Console, under the actions (one sentence on what the first one does):**
  an uncovered shift: Assigning books them at once: they are told, and so is
  the family. A condition: Accepting confirms {name} for the shift as it
  stands. The times do not change, so settle the condition with them in the
  chat. A chat: While you hold a chat, Kinshift does not answer {name}.
- **Console, empty inbox:** Nothing is waiting. A case arrives when a shift
  cannot be filled, when a caregiver says yes with a condition, or when a
  message cannot be understood.
- **Console, demo button:** Cancel a hard-to-fill shift. Under it: The first
  caregiver asked will say yes with a condition and the rest will say no, so
  both kinds of case arrive here.
- **Console, no case selected:** Pick a case from the list to see what
  happened and what you can do.
- **Console, nothing settled:** Nothing settled yet. A case moves here when
  you act on it or it is no longer needed.
- **Console, assign dialog:** Assign a caregiver to this shift. They are
  booked at once and told by message; the family is told who is coming.
  Button: Assign {name}. Way out: Cancel.
- **Console, close dialog:** Close this shift without a caregiver? The family
  is told that nobody could be arranged. This cannot be taken back here.
  Button: Close without a caregiver. Way out: Keep it open.
- **Console, chat state:** Kinshift is answering {name}. / You hold this chat.
  Kinshift is not answering {name}.
- **Console, a refused action:** the API's own sentence, then: The case has
  been reloaded.
- **Console, the lists could not be loaded:** the API's own sentence, and a
  button: Try again. In the list under it: This list was not loaded.
- **Sandbox chat, new families:** the "Write as" list has a third group, New
  families. Button: Write as a new family (while waiting: Adding…). With a
  new family chosen and no messages: No messages with {name} yet. Write as
  them below, for example “Papa ke liye raat ki care chahiye, Sector 45
  mein”. Under the list, while a new family is chosen: New families are
  answered by the front desk. Its prices are invented: {the rate card's
  lines}. Callbacks are booked in office hours, {office hours}. A refusal
  to add one (the API's own sentence) is shown under the button.
- **Enquiries, panel titles:** Open. Enquiry. Chat. Closed.
- **Enquiries, stages:** Asking for details. Offered callback times. Callback
  booked. With you. Closed.
- **Enquiries, how one ended:** Closed as won. Closed as lost. Area not
  served.
- **Enquiries, headings:** {name}’s enquiry. Once closed, how it ended.
- **Enquiries, the facts:** Care: Day, 12 hours / Night, 12 hours / 24 hours.
  Area. Starts: {weekday, day and month}. For: Their father / Their mother /
  Their husband or wife / Themselves / Their child / Someone else.
  Caregiver: No preference / A woman / A man. Price told: {the rate card's
  line}, from the rate card, or: Not told yet. Callback: {weekday and
  time}; while two are on offer: Offered {time} or {time}; otherwise: Not
  booked yet. A detail nobody has given: Not known yet. Once closed, the
  same three without "yet": Not known. Not told. Not booked. Area, when the
  enquiry ended as not served: Outside the areas served. Opened and Closed:
  how long ago. Once closed, a first row: Was: {name}’s enquiry.
- **Enquiries, one line of what is known (a row):** the known facts joined by
  commas, for example: Night, 12 hours, Sector 21, from Tue 6 Jan, for their
  father. With nothing known: Nothing known yet.
- **Enquiries, actions:** Close as won. Close as lost. While waiting:
  Closing…
- **Enquiries, under the actions (one sentence per stage):** asking: Kinshift
  is still asking {name} for details. Offered: Kinshift has offered {name}
  two callback times and is waiting for one to be picked. Booked: Call {name}
  at {time}, then close the enquiry with how it went. With you: Kinshift has
  stopped asking {name} questions. Read the chat and take it over to reply.
- **Enquiries, why it is with the owner:** a row in the facts, Reason: {the
  API's reason}.
- **Enquiries, closing dialogs:** Close this enquiry as won? / Close this
  enquiry as lost? It moves to Closed and its callback time is freed.
  {name} is not told. This cannot be taken back here. With no callback time
  held or on offer: It moves to Closed. {name} is not told. This cannot be
  taken back here. Button: Close as won / Close as lost. Way out: Keep it
  open.
- **Enquiries, empty list:** No enquiries yet. One opens when someone who is
  not a client writes in.
- **Enquiries, demo button:** A new family writes in. Under it: A simulated
  family writes in and answers each question, so you can watch an enquiry
  reach a booked callback. Once pressed: {name} is writing in. Their enquiry
  appears here in a few seconds.
- **Enquiries, none selected:** Pick an enquiry from the list to see what is
  known and what was said.
- **Enquiries, nothing closed:** Nothing closed yet. An enquiry moves here
  when you close it, or when the family lives where the agency does not work.
- **Enquiries, a refused action:** the API's own sentence, then: The enquiry
  has been reloaded.
- **Enquiries, the lists could not be loaded:** as on the console: the
  API's own sentence, and a button: Try again. In the list under it: This
  list was not loaded.
- **Enquiries, under the page:** Everyone here is invented, and so are the
  prices. In a sandbox you are the owner, so there is no sign-in.
- **Applicants, headings:** Ready for you, Interviewing, Shortlisted, Closed:
  the API's stage labels. On the right of a row: {day it finished}, or while
  interviewing: 2 of 7 answered. Under the name: the first three facts, or:
  Nothing known yet.
- **Applicants, the buttons:** Write as a new applicant (Adding…). Shortlist
  (Shortlisting…). Close (Closing…). Check the answers again (Asking…), only
  when the API lists it. In the chat: Take over the chat. Write as {name}.
  While writing: Read as the owner.
- **Applicants, under the two decisions:** Neither sends {name} anything. You
  tell them yourself, in the chat or by calling. Before it, while the
  interview is going: Either one ends the interview: nothing more is asked.
  With only Close: Closing does not send {name} anything. You tell them
  yourself, in the chat or by calling.
- **Applicants, dialogs:** Close this application? It moves to Closed. {name}
  is not told. This cannot be taken back here. Close the application / Keep it
  open. Shortlist before the interview is finished? Kinshift asks {name}
  nothing more, so the open questions stay unanswered. This cannot be taken
  back here. Shortlist / Let the interview finish.
- **Applicants, a fact with no answer:** Being asked now. Not asked yet. Once
  the interview is over: Not asked. The API's own: Not answered.
- **Applicants, a situation:** {name} wrote, over the messages. Or: Not
  answered, after being asked twice. The agency’s checklist. Under it the
  API's label and caution, then the API's words for each item and mark.
- **Applicants, before writing as one:** the API's notice (`applicant_notice`)
  in foreground text beside the field.
- **Applicants, empty:** No applicants yet. Write as one, and Kinshift
  interviews you: five questions about the work, then two about what you would
  do. With others in the lists: Nobody is waiting for you. An applicant moves
  here when their interview is finished. Just added: {name} has not written
  yet. Write as them in the chat, and their answers appear here one by one.
- **Applicants, under the page:** Everyone here is invented, and so are the
  questions and the checklist. In a sandbox you are the owner, so there is no
  sign-in.
- **Care, panel titles:** Visits. Asked once a week. In a visit: What {name}
  said. The case. What the family was told.
- **Care, how a report stands:** Report still open. Report finished. Passed to
  you. (The page's own words until the API sends some.)
- **Care, an answer:** Yes. No. In their own words. Not answered. While the
  report is open: Waiting. Not asked yet. Once it is over: Not asked.
- **Care, the case:** Waiting for you on the console, or how it ended in the
  API's words. The link: Open the case.
- **Care, what the family was told:** the note, as sent, under: Kinshift to
  {family}, {time}. Or the API's reason there is none. Before it is decided:
  Nothing yet. The note is decided after the report. About an open case, once
  it has gone: Told at {time} that the coordinator will call them.
- **Care, the weekly question:** the API's words. Asked again: {them}. Asked a
  second time. Over what they wrote: {family} wrote.
- **Care, the buttons:** A caregiver reports a problem (Adding…). Then:
  {name}’s visit is about to end. Their report opens here when it does. Ask a
  family now (Asking…). A refusal is the API's sentence, under its button.
- **Care, empty:** No visit has been reported on yet. When a visit ends,
  Kinshift asks its caregiver how it went, and the answers appear here. No
  family has been asked yet. Once a week, each client’s family is asked how
  the care has been.
- **Rules, headings:** Rules. Finding a caregiver. The front desk. Changes. On
  the right of a row: Changed, or Not saved.
- **Rules, a form:** First wave to Fifth wave. Add a wave. Take the last one
  off. From, Until, Opens, Closes. No limit / A limit, Offers. Off / On, Time
  to answer. The rate card's own names for its lines, ₹ and a day beside the
  field. Take this line off, No line, Add this line.
- **Rules, the buttons:** Save this rule (Saving…, then Saved until something
  is typed). Put back the original (Putting it back…), only on a changed rule.
- **Rules, under the form:** Takes effect, then the API's sentence. How a
  search runs: The first wave is asked. Nobody said yes: it goes to you.
- **Rules, changed somewhere else first:** the API's sentence, then: The rule
  now: {how it reads}. What you typed is still below.
- **Rules, a rule with no form here:** This rule cannot be changed on this page.
- **Rules, the history:** {day and time}, then for each rule: Was: {before}.
  Now: {after}. Empty: No rule has been changed yet. Each change is kept here
  with what it was before.
- **Rules, under the page:** as on enquiries.
- No statistics, testimonials or logos appear anywhere. The simulation
  numbers stay in the repository until there is a results page.

## Ban list

Gradients (except the metal of the phone and the tablet), gradient text, glow blobs, glass effects,
the stock section order (hero, logos, features, testimonials, pricing, call to
action), rows of identical icon cards, icons in tinted circles, cards inside
cards, a card around everything, emoji icons, small uppercase labels above
headings, pulsing "live" badges, status pills, a shadow on anything that is
not above the page, fade-up on scroll, scroll hijacking, parallax, hover lift
on cards, counting-up numbers, confetti, lorem ipsum, invented metrics, raw
hex values in components, off-scale spacing or sizes, Tailwind's built-in
colour classes, black with an acid accent.

## Verification (every screen, before it is called done)

1. Screenshot 390x844, 1280x800 and 1440x900, light and dark, into `.review/` (not in
   git), and read the images.
2. Three critique passes, each written down before any file changes:
   structure and hierarchy; type and spacing against the scales; the ban list.
   Then fix, in small changes, and screenshot again.
3. Search `web/src` for raw hex values and arbitrary Tailwind values: none
   outside the token file.
4. Keyboard only: every control reachable, focus visible.
5. Contrast script passes for every text token on every background token.
6. No sideways scroll at 390px; browser console clean.
7. Real, empty, error and long-content states all seen in a screenshot.
8. (24 Dec) The browser tests pass on a fresh database. A database with many
   sandboxes still alive makes the worker late, and tests that wait for it
   fail for no reason of theirs.
9. (23 Dec) Every movement seen part-way through, in a screenshot, and again
   with reduced motion, where the end state must be the same.
