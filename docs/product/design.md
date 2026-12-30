# Design direction

Status: every screen is on the kit (tokens, typeface, components, logo) in the
Circle identity described here. Three Storybook stories still read
`src/ui/amicus.css`. Terms follow [docs/glossary.md](../glossary.md). Every
example here is synthetic.

## Feel

**Calm, plain and exact.** Amicus is where a family keeps its medical
paperwork: a cool paper ground, slate ink, one muted slate accent with apricot
as its warm detail, round corners, and numbers that line up. Health bills are
stressful and the vocabulary is hostile, so the interface says one thing at a
time, uses the plan's own words, and always says whose move it is.

Amicus has its own identity, called Circle, so it is not mistaken for Koach or
Accanto: round shapes, Nunito Sans in place of Figtree, people shown by their
initials, and the Dusk palette of slate and apricot in place of their green.
Its mark is two people on one curved base, the second in apricot, because
Amicus looks after a family's costs together. It keeps what those apps do well: one small kit used everywhere, and
every state designed.

**Phone and desktop are both first-class.** A bill is photographed on a phone
and reconciled at a desk. Each layout is designed, neither is the other stretched.

## What the design must make obvious

- **Proposed or confirmed.** What the assistant read from a document is not
  saved. A proposal carries a dashed plum edge, says what it would change in plain
  lines, and waits for a yes. Nothing in the Log shows it as if it had happened.
- **Whose move it is.** Every expense has one next step. It is yours (pay,
  submit, attach a document, take a reimbursement), someone else's (the plan is
  processing, the provider is billing), or nobody's (settled). The colour and the
  sentence say which.
- **Not known yet is not zero.** A missing figure reads "Not known yet" or shows
  a dashed pill, never "$0.00".
- **Which amount is which.** Billed amount, allowed amount, plan paid, patient
  responsibility and amount paid are different numbers. Each keeps its glossary
  name everywhere, and the one that matters now is the largest.
- **Where a figure came from.** A figure read from a document keeps its page and
  quote behind "Why?". A figure typed by hand says so.

## Tokens

All tokens live in `src/amicus/web/frontend/src/kit/tokens.css`, each with a
light and a dark value, and `tailwind.config.ts` maps them to utilities.
Contrast is against the light ground and a card, in that order.

### Colour

| Token | Light | Role | Contrast |
| --- | --- | --- | --- |
| `ground` | `#f4f5f7` | The page; insets inside a card | |
| `ground-deep` | `#e8e8ea` | Tracks, the secondary button, hover on an inset | |
| `card` | `#ffffff` | Cards, sheets, inputs | |
| `ink` | `#28303c` | Text and figures | 12.2, 13.3 |
| `muted` | `#555b65` | Secondary text | 6.3, 6.8 |
| `faint` | `#626871` | Placeholders, "Not known yet" | 5.2, 5.6 |
| `line` / `line-strong` | `#e1e2e4` / `#c5c7ca` | Dividers; a sheet's grabber | |
| `edge` | `#898d94` | The edge of anything typed into | 3.1, 3.3 |
| `pine` | `#485d78` | Slate, the one accent: the primary action, the current tab | 6.2, 6.8; white on it: 6.8 |
| `pine-soft` | `#eef0f2` | Slate tint; settled in your favour | slate on it: 5.9 |
| `peach` / `peach-soft` | `#e19a72` / `#f8e8df` | Apricot, the detail: the second person in the mark, a second initial, a share of a chart. Never text | 2.1, 2.3; ink on the tint: 11.2 |
| `honey` / `honey-soft` | `#784600` / `#f2ede7` | Waiting on someone else; due soon | 7.2, 7.9 |
| `danger` / `danger-soft` | `#992638` / `#f5eaec` | Money at risk; something Amicus failed to do; deleting | 7.2, 7.8 |
| `sky` / `sky-soft` | `#1d526e` / `#eaeff1` | For your information; nothing to do | 7.8, 8.5 |
| `plum` / `plum-soft` | `#624e82` / `#f0eef3` | The assistant: its mark and what it proposes | 6.6, 7.2 |
| `stone-soft` | `#f0f1f1` | Does not apply | muted on it: 6.0 |

`pine` is the name the first palette gave the accent. The name stayed when the
values changed, so `pine` is slate, and `pine-strong` is the same slate, kept
for text. `peach` is apricot.

Rules:

- **One accent.** Slate is the only colour that means "act" or "done". Every
  other hue means one thing and appears as a tint with its own text colour.
  Apricot is decoration and never the only sign of anything: it is 2:1 against
  the page, so where it fills a chart's bar the bar has a darker edge.
- **Each status has one tone.** Slate: processed, paid, received, ready to
  reimburse. Honey: submitted, appealed, wait for EOB. Danger: denied, not
  submitted, missing document, balance due. Sky: insurance first, eligible once
  paid, partly received. Stone: no claim, not eligible. Plum, dashed: proposed.
- **A person keeps one colour.** Initials and the Spending chart take slate,
  apricot, honey and plum, the four furthest apart, in the order of the
  Entity's people. An initial is ink on a 30% tint of its colour.
- **Red means money is at risk or something failed.** It is never decoration and
  never a count of what you spent.
- **Colour is never alone.** Every coloured state also has a word or an icon.
- **Dark is the same names with night values** (ground `#1c2027`, card
  `#272e38`, ink `#eff2f7`, slate `#bacbe1` with the ground colour as the text
  on it, apricot `#f5b68a`). Every text colour is at least 4.5:1 on the ground,
  a card and its own tint in both themes; the lowest measured on a rendered
  screen is 5.0:1. Each colour
  is `light-dark(day, night)`, so the nearest `.kit` element's `color-scheme`
  decides: the system's, unless `data-theme` pins light or dark.

### Type

One family, embedded: **Nunito Sans** (variable, 200 to 1000, SIL Open Font
License, `src/kit/fonts/`), a rounded face of Amicus's own. Figures are tabular,
so amounts line up down a column.

| Step | Size / line | Used for |
| --- | --- | --- |
| `3xl` | 32 / 36 | Screen title from md |
| `title` | 28 / 32 | Screen title on a phone |
| `xl` | 22 / 28 | A provider's name, a lead amount, a sheet's title |
| `lg` | 19 / 24 | The wordmark, a small name |
| `label` | 17 / 22 | Section label |
| `base` | 16 / 24 | Anything typed into, so iOS never zooms |
| `sm` | 15 / 22 | Body: rows, buttons, sentences |
| `xs` | 13 / 18 | Secondary lines and hints |
| `2xs` | 12 / 16 | The floor: pill and tab labels |

Weights are 400 for reading, 650 for names, amounts and buttons (Nunito Sans
draws lighter than its number), 700 for a screen title, 800 for an initial and
900 for the wordmark, which is lowercase. Nothing is set in capitals; labels are
sentence case.

The landing page is read, not used, so its text is set heavier, larger and
darker than the app's: the headline at 900 and up to 72 px with its second
sentence in slate, section titles at 800 and 40 px, card titles at 700 and
22 px, and sentences in ink at 16 px or more. Muted is kept for its small print.

### Space, radius, elevation and motion

- **Rhythm.** A 4-point grid: 16 between cards and inside one, 8 between related
  controls, 12 inside an inset.
- **Radius.** Round, never square: 23 for a card, 26 for a button or inset (a
  pill at a button's height), 22 for an input, 30 for a sheet, full for pills
  and the segmented control. A chat bubble has one 3-point corner, toward its
  speaker.
- **Elevation.** A card sits on the ground with a 1-point hairline and no shadow.
  Only a sheet, a menu and the chat dock float.
- **Tap targets.** Every control answers a tap of at least 44 by 44 points. One
  drawn smaller extends its hit area (`tap-44`).
- **Motion.** A sheet rises over 260 ms on a settling curve while its scrim
  fades in, and a button presses to 97% over 150 ms. Nothing moves on its own,
  and reduced motion turns all of it off.

## Layout

Two layouts, one app: the same routes and content order at every width. The
shell owns the switch, so screens never build their own navigation.

- **Phone, below 768 wide.** One column with four tabs fixed to the bottom
  edge: Log, Chat, Spending, Settings. Four is the most a phone holds; a new
  screen opens from one of these, as the glossary does from Settings. Content
  clears the notch and the tabs clear the home indicator.
- **Wide, from 768.** A sidebar holds the logo, the Entity switcher, the tabs
  as rows, and the glossary below them. The Log is the home screen, at most 768
  wide so lines stay readable. From 1100 Chat is a panel beside it, so a
  confirmed proposal visibly updates the Log next to it; below 1100 it opens
  over the window.
- **Detail** is a pane beside the list from 1024 and a sheet on a phone.
- **Sheets** are bottom sheets on a phone and centred dialogs from 768.
- Features that are not built are never tabs. They are listed once, quietly, as
  "Coming soon": under the tabs in the sidebar, and at the foot of Settings on a
  phone.

## Components

One of each, in `src/amicus/web/frontend/src/kit/`, shown in Storybook under
Foundation in both themes and at 390 px.

- **Button.** Primary (slate fill, one per card or sheet), secondary
  (`ground-deep` fill, no outline), ghost (slate text, for row actions), danger
  (red text). Only what is typed into has an outline.
- **Icon button.** 44 points, no border, always with a spoken label.
- **Field.** A label above the control, a hint below, and the reason it can't be
  saved in place of the hint.
- **Segmented.** Two to five choices on a tinted track; the chosen one lifts
  onto a card.
- **Pill.** Where something stands, in words, in its one tone. Dashed for
  proposed and not known yet.
- **Card.** Kept for what you act on. Lists sit on the ground as ruled rows.
  Tones are states: plain, plum (a proposal: plum tint with a dashed outline
  until it is confirmed), pine (empty, an invitation), stone (does not apply).
- **Avatar.** A person as their first initial in a round tint, in their own
  colour. The name is always written beside it.
- **Notice.** One sentence about what happened or what to do next.
- **Sheet.** Title, Close at the top right, the body scrolling, the actions in
  reach at the foot.
- **Empty** and **Skeleton.** What belongs here and the one way to start; rows
  that hold the screen's shape while it loads.
- **Icon.** One line set, 24-point paths drawn at 1.6. No emoji.

## Chat

Chat carries over what works in Koach and Accanto.

- **It sits beside what it changes** (Accanto). On a wide screen the panel is
  next to the Log and Settings. It starts open and is put away with Close, which
  leaves a narrow rail with the assistant's mark to bring it back: nothing floats
  over the screen beside it. It can fill the window with the conversation list
  beside it. On a phone it is the tab beside the Log and opens full screen. It is
  one chat shown two ways, so what is typed survives the switch.
- **The composer is always one tap away** (Koach's "Tell Koach"). It is quiet:
  attach at the left, send at the right, "Enter to send" as a hint. Attach takes
  a PDF, screenshot or photo, up to ten in one message, and they arrive the way
  the person has them: picked, dropped on the chat, pasted from the clipboard, or
  photographed with a phone's camera. Each waits as a chip with a thumbnail, and
  a file that cannot be sent is left out with the reason.
- **Several documents are reviewed as a batch.** Each file, and each claim on an
  EOB, is read into its own card. A value the model was unsure of is named on
  the card's face as "Check this". Above the composer, one button confirms the
  cards with nothing to check; a card with something to check is confirmed on
  its own. A saved card opens its expense in the Log.
- **Replies are Markdown**: bold figures, lists and tables, since answers about
  costs are mostly numbers.
- **What you said is a slate bubble at the right; a reply is a card-coloured
  bubble at the left**, beside the assistant's mark.
- **A proposal is a short card** with a dashed plum edge: one title line that says
  what changes, the three or four figures that matter, then Confirm and Dismiss.
  Edit opens the full fields in a sheet.
- **"Why?" shows the source** (Koach's "Looked at…", Palinsesto's "Why?"): the
  page and quoted line each figure was read from, and which records the
  assistant read to answer.
- **Proposals that wait are counted** on the Chat tab and in the chat's header,
  across every conversation (Accanto), and the count goes to the proposal, so
  one never scrolls out of reach.
- **Suggestions appear only in an empty conversation**, as prompts you can send.
- **States**: an empty conversation says what to attach or ask, a reply in
  progress shows the assistant's mark and how many documents are being read, and
  a failed send keeps what you typed and attached.
- **The model and what it was sent** are stated once in the panel's header menu,
  not under every reply.

## Log

The Log is planned around the proposed roll-up of **visit, claim and service
line** (working names; the glossary decides them): a visit rolls up the claims
each provider sent for it, and a claim rolls up its service lines. If the roll-up
is not adopted, a row is one expense and the rest holds.

- **A row is a visit**, drawn as its own round card led by the patient's
  initial. Line one is the provider or a summary and the date and patient. Line two is the next step as a sentence. At the right is the amount
  that matters now and one pill, in the tone of whose move it is.
- **Open a visit to see its claims**, one row each with the provider, the claim
  number (copyable), and what the plan decided. Open a claim to see its service
  lines with billed amount, allowed amount, plan paid and patient responsibility.
- **Totals roll up and say what they don't know.** A visit's figure sums its
  claims; if a claim has no EOB yet, the total reads "Not known yet" for that
  part, never a smaller number.
- **Filters are one segmented control**: All, Needs you, Waiting, Settled, with
  the patient as a second choice. They replace the five summary cards.
- **Deductible and out-of-pocket progress** sits above the list, per person with
  the family total, as meters.
- **Search** finds a claim number or a provider.
- **Detail** shows documents, reimbursements and the claim's dates, with Record
  reimbursement and Record claim as sheets.

## States

Every screen has a designed empty, loading and failed state, and each has a
story. Loading keeps the screen's shape with skeleton rows. Empty says what
belongs here and offers the one way to start. A failure says what Amicus could
not do in one sentence, keeps what was typed, and offers the retry.

## Proof

Each screen's stories show its states at 390 × 844 and 1440 × 900, in light and
dark, on the fixtures in `src/stories/mocks/`. Reviewed synthetic screenshots go
in `docs/screenshots/`, captured from a seeded workspace and never a real one.

## Build order

1. **Foundation** (done): this document, tokens, the typeface, the kit and its
   stories, the logo, favicon and page title.
2. **Shell**: sidebar and bottom tabs, the Entity switcher, the theme choice,
   and the kit's root on the app.
3. **Chat**, as above.
4. **Log**, as above, on whichever model is adopted.
5. **Settings and states**: row-based Settings, the remaining states, and
   `src/ui/amicus.css` removed.
