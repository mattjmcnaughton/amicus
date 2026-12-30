import { type FormEvent, type ReactNode, useId, useState } from "react";
import {
  Icon,
  type IconName,
  Kit,
  Logo,
  Notice,
  Pill,
  Segmented,
  buttonClass,
  inputClass,
} from "../../kit";
import { ApiError, requestAccess } from "../api";

// The signed-out landing page. Every name, figure and screenshot on it is invented.

// The text carries this page, so it is set heavier, larger and darker than in the
// app: the headline at the heaviest weight, titles extra bold, and sentences in
// ink, with muted kept for the small print.
const headline =
  "text-[2.75rem] font-black leading-[1.02] tracking-tight lg:text-[4rem] xl:text-[4.5rem]";
const lead = "max-w-xl text-lg font-medium text-ink md:text-xl";
const cardTitle = "text-xl font-bold text-ink";
const cardBody = "text-base text-ink";

const GITHUB = "https://github.com/mattjmcnaughton/amicus";
const SIGN_IN = "/api/auth/login";

const steps: [IconName, string, string][] = [
  [
    "attach",
    "Drop in the paperwork",
    "Photograph a bill or receipt, or attach an EOB or your plan's Summary of Benefits and Coverage.",
  ],
  [
    "spark",
    "Amicus proposes, you confirm",
    "It reads the document, quotes where each figure came from, and drafts the expense. Nothing is saved until you say yes.",
  ],
  [
    "check",
    "Follow it until it's settled",
    "Claims, payments and HSA, FSA or insurance reimbursements stay linked, and each visit says whose move it is.",
  ],
];

const privacy: [string, string][] = [
  [
    "Zero-retention AI",
    "Models are reached only through OpenRouter's zero-data-retention endpoints, with data collection denied.",
  ],
  [
    "Your own key",
    "Amicus uses your OpenRouter key, never a shared one. It's stored encrypted and shown only by its last four characters.",
  ],
  [
    "Encrypted documents",
    "Each uploaded bill or EOB is encrypted with its own AES-256-GCM key, and chat messages and quoted lines are encrypted too. The server decrypts them only to show you or to send to your own model.",
  ],
  [
    "No telemetry",
    "No analytics or trackers. Logs carry event names and counts, never amounts, names or document text.",
  ],
];

const soon: [string, string][] = [
  ["Denial management", "Spot a denied claim, see why, and draft the appeal."],
  [
    "Preventive care checks",
    "Flag a preventive visit that should have cost $0, and remind you when one is due.",
  ],
  [
    "Find care and prices",
    "Search for in-network providers and what a service costs, on your own search key.",
  ],
  ["Export for HSA", "A record of every HSA distribution with its receipt, ready for tax time."],
];

// Derived from synthetic captures in docs/screenshots by scripts/render_landing_shots.sh.
const screens = [
  {
    key: "chat",
    name: "Chat",
    caption: "Ask about a bill, a claim or your plan, and confirm what Amicus proposes.",
  },
  {
    key: "log",
    name: "Log",
    caption: "Chat beside the Log: what you paid, what you owe and what's ready to reimburse.",
  },
] as const;
type ScreenKey = (typeof screens)[number]["key"];

/** Single-user for now: anyone may leave an email. The answer never says whether it was already listed. */
function RequestForm({ autoFocus }: { autoFocus?: boolean }) {
  const id = useId();
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setState("sending");
    setError("");
    try {
      await requestAccess({
        email: String(form.get("email") ?? ""),
        note: String(form.get("note") ?? ""),
        website: String(form.get("website") ?? ""),
      });
      setState("sent");
    } catch (failure) {
      setState("idle");
      setError(
        failure instanceof ApiError && failure.status === 422
          ? "Enter a valid email."
          : failure instanceof ApiError
            ? failure.message
            : "Could not send. Try again.",
      );
    }
  }

  if (state === "sent")
    return (
      <Notice tone="pine">
        <b>You're on the list.</b> You'll get an email if a spot opens.
      </Notice>
    );
  return (
    <form className="space-y-2" onSubmit={(e) => void submit(e)}>
      <div className="flex flex-col gap-2 sm:flex-row">
        <label className="sr-only" htmlFor={`${id}-email`}>
          Email
        </label>
        <input
          id={`${id}-email`}
          name="email"
          type="email"
          required
          maxLength={320}
          autoComplete="email"
          placeholder="Your email"
          className={`${inputClass} sm:flex-1`}
          // biome-ignore lint/a11y/noAutofocus: Only after a refused sign-in, where the form is the next step.
          autoFocus={autoFocus}
        />
        <button
          type="submit"
          className={`${buttonClass("primary")} min-h-11 shrink-0`}
          disabled={state === "sending"}
        >
          Request access
        </button>
      </div>
      <label className="sr-only" htmlFor={`${id}-note`}>
        Note (optional)
      </label>
      <input
        id={`${id}-note`}
        name="note"
        maxLength={500}
        autoComplete="off"
        placeholder="What would you use it for? (optional)"
        className={inputClass}
      />
      {/* Hidden from people; a bot that fills it in is answered but not stored. */}
      <input
        name="website"
        tabIndex={-1}
        autoComplete="off"
        aria-hidden="true"
        className="absolute -left-[9999px] size-px opacity-0"
      />
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </form>
  );
}

/** For now Amicus is something you run yourself. */
function SelfHost() {
  return (
    <p className="text-sm text-muted">
      For now, Amicus is meant to be self-hosted: it's open source, and you can run your own copy
      from{" "}
      <a className="font-semibold text-pine-strong underline" href={GITHUB}>
        GitHub
      </a>
      . Requests help decide whether a hosted version is worth running.
    </p>
  );
}

/** The hero preview: an EOB attached, the assistant's reading, and the expense it proposes. */
function Preview() {
  const figures: [string, string][] = [
    ["Billed amount", "$310.00"],
    ["Plan paid", "$231.80"],
    ["Patient responsibility", "$78.20"],
  ];
  return (
    <figure
      aria-label="Example: Amicus reading an EOB"
      className="space-y-3 rounded-sheet bg-card p-4 shadow-pop sm:p-5"
    >
      <div className="ml-auto w-fit max-w-[85%] space-y-2 rounded-3xl rounded-br-[3px] bg-pine px-4 py-2.5 text-on-pine">
        <span className="flex items-center gap-1.5 text-xs opacity-90">
          <Icon name="document" /> eob-willowbrook-dermatology.pdf
        </span>
        <p className="text-sm">The EOB for Robin's skin check came today.</p>
      </div>
      <div className="space-y-2">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-plum">
          <Icon name="spark" /> Amicus
        </span>
        <p className="text-sm">
          The plan processed the claim from <b>Willowbrook Dermatology</b> and paid $231.80. Robin
          owes <b>$78.20</b>. Here's the expense:
        </p>
      </div>
      <div className="space-y-3 rounded-3xl bg-plum-soft p-3.5 outline-dashed outline-1 -outline-offset-1 outline-plum/50">
        <div className="flex items-start justify-between gap-2">
          <span>
            <span className="block text-sm font-semibold">Add an expense to the Log</span>
            <span className="block text-xs text-muted">
              Robin · Willowbrook Dermatology · Dec 3
            </span>
          </span>
          <Pill tone="plum" dashed>
            Proposed
          </Pill>
        </div>
        <dl className="grid grid-cols-3 gap-2">
          {figures.map(([label, amount]) => (
            <div key={label}>
              <dt className="text-2xs text-muted">{label}</dt>
              <dd className="font-semibold">{amount}</dd>
            </div>
          ))}
        </dl>
        {/* A picture of the buttons, not controls: nothing here can be confirmed. */}
        <div aria-hidden="true" className="pointer-events-none flex gap-1">
          <span className={buttonClass("primary")}>Confirm</span>
          <span className={buttonClass("ghost")}>Edit</span>
          <span className={buttonClass("ghost")}>Dismiss</span>
          <span className={`${buttonClass("ghost")} ml-auto`}>Why?</span>
        </div>
      </div>
    </figure>
  );
}

/** The real app on synthetic data. */
function Tour() {
  const [shown, setShown] = useState<ScreenKey>("chat");
  const screen = screens.find((s) => s.key === shown) ?? screens[0];
  return (
    <Section id="ld-tour" title="See it in action">
      <div className="w-60">
        <Segmented
          legend="Screen"
          hideLegend
          value={shown}
          options={screens.map((s) => [s.key, s.name])}
          onChange={setShown}
        />
      </div>
      <figure className="overflow-hidden rounded-sheet bg-card shadow-pop">
        <img
          src={`/screenshots/${screen.key}-light.webp`}
          alt={`Amicus's ${screen.name} screen with example data`}
          width={1600}
          height={1000}
          loading="lazy"
          className="block h-auto w-full"
        />
        <figcaption className="border-t border-line px-5 py-3.5 text-base font-medium text-ink">
          {screen.caption}
        </figcaption>
      </figure>
    </Section>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="space-y-6">
      <h2
        id={id}
        className="text-title font-extrabold tracking-tight md:text-[2.5rem] md:leading-[1.1]"
      >
        {title}
      </h2>
      {children}
    </section>
  );
}

export function Landing({
  refused,
}: {
  /** Auth0 signed this person in, but their email is not on the allowlist. */
  refused?: boolean;
}) {
  return (
    <Kit className="min-h-dvh">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 pt-[max(var(--safe-top),1.25rem)] md:px-8">
        <Logo />
        <a className={buttonClass("ghost")} href={SIGN_IN}>
          Sign in
        </a>
      </header>

      <main className="mx-auto max-w-6xl space-y-20 px-5 pt-10 pb-20 md:space-y-28 md:px-8 md:pt-12">
        <section className="grid items-center gap-10 md:grid-cols-[1.1fr_1fr] md:gap-14">
          <div className="space-y-6">
            <Pill tone={refused ? "honey" : "pine"}>
              {refused ? "Not on the list yet" : "Private beta"}
            </Pill>
            {refused ? (
              <>
                <h1 className={`${headline} [text-wrap:balance]`}>
                  That email isn't on the list yet.
                </h1>
                <p className={lead}>Leave it here and you'll hear back if a spot opens.</p>
              </>
            ) : (
              <>
                <h1 className={headline}>
                  <span className="block [text-wrap:balance]">Money back in your pocket.</span>
                  <span className="block text-pine-strong [text-wrap:balance]">
                    Time back on your calendar.
                  </span>
                </h1>
                <p className={lead}>
                  Amicus reads your family's bills and EOBs, proposes each expense, and follows each
                  claim until the plan pays and your HSA or FSA pays you back. You confirm
                  everything.
                </p>
              </>
            )}
            <div className="max-w-xl space-y-3">
              <RequestForm autoFocus={refused} />
              <SelfHost />
              <p className="text-sm text-muted">
                {refused ? "Signed in with the wrong email? " : "Already in? "}
                <a className="font-semibold text-pine-strong underline" href={SIGN_IN}>
                  {refused ? "Use another email" : "Sign in"}
                </a>
              </p>
            </div>
          </div>
          <Preview />
        </section>

        <Section id="ld-how" title="How it works">
          <ol className="grid gap-4 md:grid-cols-3">
            {steps.map(([icon, title, body], n) => (
              <li key={title} className="space-y-3 rounded-3xl bg-card p-6 shadow-soft">
                <span className="flex items-center gap-3">
                  <span className="grid size-10 place-items-center rounded-full bg-pine text-on-pine">
                    <Icon name={icon} className="size-5" />
                  </span>
                  <span className="text-sm font-bold text-pine-strong">Step {n + 1}</span>
                </span>
                <h3 className={cardTitle}>{title}</h3>
                <p className={cardBody}>{body}</p>
              </li>
            ))}
          </ol>
        </Section>

        <Tour />

        <Section id="ld-privacy" title="Private by design">
          <p className="max-w-2xl text-lg font-medium text-ink">
            Health and money are the two things people least want to hand over. Amicus is built so
            you don't have to: it runs on your server, on your key, and keeps nothing about you that
            you didn't put there.
          </p>
          <ul className="grid gap-4 sm:grid-cols-2">
            {privacy.map(([title, body]) => (
              <li key={title} className="flex gap-4 rounded-3xl bg-card p-6 shadow-soft">
                <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-pine text-on-pine">
                  <Icon name="check" />
                </span>
                <div className="space-y-1.5">
                  <h3 className={cardTitle}>{title}</h3>
                  <p className={cardBody}>{body}</p>
                </div>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="ld-soon" title="Coming soon">
          <ul className="grid gap-x-8 gap-y-5 sm:grid-cols-2">
            {soon.map(([title, body]) => (
              <li key={title} className="space-y-1.5 border-t border-line-strong pt-4">
                <div className="flex items-center gap-2">
                  <h3 className={cardTitle}>{title}</h3>
                  <Pill tone="stone" dashed>
                    Soon
                  </Pill>
                </div>
                <p className={cardBody}>{body}</p>
              </li>
            ))}
          </ul>
        </Section>
      </main>

      <section aria-labelledby="ld-end" className="border-t border-line bg-pine-soft px-5 py-16">
        <div className="mx-auto max-w-xl space-y-5 text-center">
          <h2
            id="ld-end"
            className="text-[2rem] font-black leading-[1.1] tracking-tight [text-wrap:balance] md:text-[3rem]"
          >
            Know what you owe, and what you're owed.
          </h2>
          <p className="text-lg font-medium text-ink">
            Amicus is in a private beta. Leave your email to join.
          </p>
          <div className="space-y-3 text-left">
            <RequestForm />
            <SelfHost />
          </div>
        </div>
      </section>

      <footer className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-8 text-sm text-muted md:px-8">
        <Logo wordmark={false} />
        <span>
          Open source on{" "}
          <a className="font-semibold text-pine-strong underline" href={GITHUB}>
            GitHub
          </a>
          . Every example on this page is invented.
        </span>
      </footer>
    </Kit>
  );
}
