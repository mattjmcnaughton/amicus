import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef } from "react";
import { Icon, type IconName } from "./Icon";
import "./kit.css";

export { Icon, type IconName, iconNames } from "./Icon";
export { Markdown } from "./Markdown";

// Amicus's shared pieces (docs/product/design.md, Components): one of each, on the
// tokens in tokens.css, so a change to how Amicus looks lands here once. They
// render under an element with the class "kit".

/** The root every kit screen sits in. `theme` pins light or dark; without it the system decides. */
export function Kit({
  theme,
  className = "",
  children,
}: { theme?: "light" | "dark"; className?: string; children: ReactNode }) {
  return (
    <div className={`kit ${className}`} data-theme={theme}>
      {children}
    </div>
  );
}

// Controls are quiet: one filled button per card or sheet, the rest on a tint
// with no outline, row actions as slate text. Drawn 40 tall; tap-44 keeps the
// hit area. A press settles in 150 ms.
const press =
  "transition-[background-color,color,transform,filter] duration-150 ease-out active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50";

const BUTTONS = {
  primary: "justify-center bg-pine px-4 text-on-pine hover:brightness-110",
  secondary: "justify-center bg-ground-deep px-4 text-ink hover:bg-line",
  ghost: "px-2.5 text-pine-strong hover:bg-pine-soft",
  danger: "px-2.5 text-danger hover:bg-danger-soft",
};
export type ButtonVariant = keyof typeof BUTTONS;

/** A button's classes, for a link that should look like one. */
export const buttonClass = (variant: ButtonVariant = "secondary") =>
  `tap-44 inline-flex min-h-10 items-center gap-1.5 rounded-2xl text-sm font-semibold ${press} ${BUTTONS[variant]}`;

export function Button({
  variant = "secondary",
  icon,
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; icon?: IconName }) {
  return (
    <button type="button" {...props} className={`${buttonClass(variant)} ${className}`}>
      {icon && <Icon name={icon} />}
      {children}
    </button>
  );
}

/** An icon with no border: a tint appears on hover and press. Always has a spoken label. */
export function IconButton({
  icon,
  label,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { icon: IconName; label: string }) {
  return (
    <button
      type="button"
      {...props}
      aria-label={label}
      className={`grid size-11 shrink-0 place-items-center rounded-full text-muted transition-[background-color,color,transform] duration-150 active:scale-95 active:bg-ground-deep disabled:opacity-50 hover:bg-ground-deep hover:text-ink ${className}`}
    >
      <Icon name={icon} className="size-5" />
    </button>
  );
}

/** Anything typed into: the one place the 3:1 edge is drawn. 16 px, so iOS never zooms. */
export const inputClass =
  "block min-h-11 w-full rounded-xl border border-edge bg-card px-4 text-base text-ink transition-colors placeholder:text-faint focus:border-pine aria-[invalid]:border-danger";

/**
 * A label above a control, with a hint or the reason it can't be saved below.
 * Spread what `children` receives onto the control, so both are read with it.
 */
export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string;
  hint?: string;
  error?: string;
  children: (control: {
    id: string;
    "aria-describedby"?: string;
    "aria-invalid"?: true;
  }) => ReactNode;
}) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-semibold">
        {label}
      </label>
      {children({
        id,
        "aria-describedby": note ? `${id}-note` : undefined,
        "aria-invalid": error ? true : undefined,
      })}
      {note && (
        <p id={`${id}-note`} className={`text-xs ${error ? "text-danger" : "text-muted"}`}>
          {note}
        </p>
      )}
    </div>
  );
}

/** One of a few choices on a tinted track; the chosen one lifts onto a card. */
export function Segmented<T extends string>({
  legend,
  hideLegend,
  value,
  options,
  onChange,
}: {
  legend: string;
  /** Keep the legend for screen readers only, such as a filter whose choices explain it. */
  hideLegend?: boolean;
  value: T;
  options: [T, ReactNode][];
  onChange: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className="min-w-0">
      <legend className={hideLegend ? "sr-only" : "mb-1.5 text-sm font-semibold"}>{legend}</legend>
      <div className="grid auto-cols-[minmax(max-content,1fr)] grid-flow-col gap-0.5 overflow-x-auto rounded-full bg-ground-deep p-1">
        {options.map(([choice, label]) => (
          <label
            key={choice}
            className={`relative flex min-h-10 items-center justify-center gap-1.5 whitespace-nowrap rounded-full px-3 text-sm font-semibold transition-[background-color,color,box-shadow] duration-150 has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-pine ${
              value === choice
                ? "bg-raised text-pine-strong shadow-soft"
                : "text-muted hover:text-ink"
            }`}
          >
            <input
              type="radio"
              name={name}
              value={choice}
              checked={value === choice}
              onChange={() => onChange(choice)}
              className="absolute inset-0 size-full cursor-pointer appearance-none rounded-full focus-visible:outline-none"
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/**
 * One of a few choices that each need a line of explanation: a row per choice,
 * the chosen one tinted. Use Segmented when the labels explain themselves.
 */
export function Choice<T extends string>({
  legend,
  options,
  value,
  disabled = false,
  onChange,
}: {
  legend: string;
  /** Each choice: its value, its label, and the line that explains it. */
  options: [T, string, string][];
  value: T;
  disabled?: boolean;
  onChange: (value: T) => void;
}) {
  return (
    <fieldset className="min-w-0 space-y-1" disabled={disabled}>
      <legend className="mb-1.5 text-sm font-semibold">{legend}</legend>
      {options.map(([key, label, help]) => (
        <label
          key={key}
          className={`flex items-start gap-3 rounded-2xl px-3 py-2.5 transition-colors duration-150 ${
            value === key ? "bg-pine-soft" : disabled ? "" : "hover:bg-ground-deep"
          } ${disabled ? "" : "cursor-pointer"}`}
        >
          <input
            type="radio"
            name={legend}
            checked={value === key}
            onChange={() => onChange(key)}
            className="mt-1 size-4 shrink-0 accent-[var(--color-pine)]"
          />
          <span className="min-w-0">
            <span className="block font-semibold">{label}</span>
            <span className="block text-sm text-muted">{help}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

const CARDS = {
  plain: "bg-card shadow-soft",
  // Something the assistant proposes: it waits for a yes, so its outline is dashed.
  plum: "bg-plum-soft outline-dashed outline-1 -outline-offset-1 outline-plum/50",
  // Nothing here yet, or an invitation to start.
  pine: "bg-pine-soft",
  // Set aside: does not apply.
  stone: "bg-stone-soft",
};

/** A card is kept for what the person acts on; lists sit on the ground as ruled rows. */
export function Card({
  tone = "plain",
  className = "",
  children,
}: { tone?: keyof typeof CARDS; className?: string; children: ReactNode }) {
  return <div className={`rounded-3xl p-4 ${CARDS[tone]} ${className}`}>{children}</div>;
}

/** A screen's title. */
export const screenTitle = "text-title font-bold tracking-tight md:text-3xl";

/** A section's label: semibold, sentence case, never capitals. */
export const sectionLabel = "text-label font-semibold text-ink";

/** A titled part of a screen: its label, a line about it, one action, then its content. */
export function Section({
  title,
  note,
  action,
  children,
}: { title: string; note?: ReactNode; action?: ReactNode; children?: ReactNode }) {
  return (
    <section className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-0.5">
          <h2 className={sectionLabel}>{title}</h2>
          {note && <p className="max-w-prose text-sm text-muted">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/** A list set on the ground as ruled rows, and one of its rows. */
export const rowsClass = "divide-y divide-line border-y border-line";
export const rowClass = "flex min-h-12 flex-wrap items-center gap-x-3 gap-y-1 py-2";

// [fill, text]
const PILLS = {
  pine: ["bg-pine-soft", "text-pine-strong"],
  honey: ["bg-honey-soft", "text-honey"],
  danger: ["bg-danger-soft", "text-danger"],
  sky: ["bg-sky-soft", "text-sky"],
  plum: ["bg-plum-soft", "text-plum"],
  stone: ["bg-stone-soft", "text-muted"],
};
export type Tone = keyof typeof PILLS;

/**
 * Where something stands, in words. Each tone means one thing (design.md, Colour).
 * `dashed` marks what is proposed or not known yet: an outline, never a fill.
 */
export function Pill({
  tone = "stone",
  dashed,
  icon,
  children,
}: { tone?: Tone; dashed?: boolean; icon?: IconName; children: ReactNode }) {
  const [fill, text] = PILLS[tone];
  return (
    <span
      className={`inline-flex min-h-6 items-center gap-1 whitespace-nowrap rounded-full px-2.5 text-2xs font-semibold ${text} ${
        dashed ? "border border-dashed border-current" : fill
      }`}
    >
      {icon && <Icon name={icon} className="size-3.5" />}
      {children}
    </span>
  );
}

// Each person's colour, as a tint under an ink initial: slate first, then apricot,
// honey and plum, the four that are furthest apart, so a family of four each
// keeps a colour of their own. The Spending chart draws them in the same order.
const AVATARS = ["bg-pine/30", "bg-peach/30", "bg-honey/30", "bg-plum/30"];

/**
 * A person, as their first initial in a round tint. `index` is their place among
 * the people of the Entity, so each keeps one colour wherever they appear. The
 * name is always written beside it; the initial is never the only label.
 */
export function Avatar({
  name,
  index = 0,
  className = "",
}: { name: string; index?: number; className?: string }) {
  const fill = AVATARS[Math.max(index, 0) % AVATARS.length];
  return (
    <span
      aria-hidden="true"
      className={`grid size-[1.875rem] shrink-0 place-items-center rounded-full text-xs font-extrabold text-ink ${fill} ${className}`}
    >
      {name.trim().charAt(0).toUpperCase()}
    </span>
  );
}

const NOTICES = {
  danger: ["bg-danger-soft text-danger", "alert"],
  honey: ["bg-honey-soft text-honey", "clock"],
  sky: ["bg-sky-soft text-sky", "info"],
  pine: ["bg-pine-soft text-pine-strong", "check"],
} as const;

/** One sentence about what happened or what to do next. Red is an alert and is read out at once. */
export function Notice({
  tone = "danger",
  children,
}: { tone?: keyof typeof NOTICES; children: ReactNode }) {
  const [classes, icon] = NOTICES[tone];
  return (
    <p
      role={tone === "danger" ? "alert" : undefined}
      className={`flex gap-2 rounded-2xl px-3 py-2 text-sm ${classes}`}
    >
      <Icon name={icon} className="mt-[0.1875rem] size-4" />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

/** A screen or list with nothing in it yet: what belongs here and the one way to start. */
export function Empty({
  icon,
  title,
  action,
  children,
}: { icon: IconName; title: string; action?: ReactNode; children?: ReactNode }) {
  return (
    <Card tone="pine" className="flex flex-col items-start gap-3 p-5">
      <span className="grid size-10 place-items-center rounded-full bg-card text-pine-strong">
        <Icon name={icon} className="size-5" />
      </span>
      <div className="space-y-1">
        <h2 className={sectionLabel}>{title}</h2>
        {children && <p className="max-w-prose text-sm text-muted">{children}</p>}
      </div>
      {action}
    </Card>
  );
}

/** Rows standing in for content that is loading, so the screen keeps its shape. */
export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div aria-busy="true" className="kit-skeleton space-y-3">
      <span className="sr-only">Loading</span>
      {Array.from({ length: rows }, (_, row) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: identical placeholders that never reorder
        <div key={row} className="space-y-2">
          <div className="h-4 w-2/5 rounded-full bg-ground-deep" />
          <div className="h-3 w-3/5 rounded-full bg-ground-deep" />
        </div>
      ))}
    </div>
  );
}

/**
 * The one sheet: a bottom sheet on a phone and a centred dialog from md up, with
 * the title, Close at the top right, the body scrolling, and a footer that stays
 * in reach. Escape and Close both call `onClose`; `busy` holds it open during a save.
 * It renders in place, to stay under .kit, so its margins are set with ! and a
 * parent's space-y cannot move it.
 */
export function Sheet({
  title,
  busy,
  onClose,
  footer,
  children,
}: {
  title: string;
  busy?: boolean;
  onClose: () => void;
  footer?: ReactNode;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useEffect(() => {
    dialog.current?.showModal();
    // Start in the first field, not on Close.
    body.current?.querySelector<HTMLElement>("input, select, textarea")?.focus();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="kit-sheet !m-0 fixed inset-x-0 top-auto bottom-0 max-h-[92dvh] w-full max-w-none overflow-hidden rounded-t-sheet bg-card p-0 text-ink shadow-sheet md:inset-0 md:!m-auto md:h-fit md:max-h-[85dvh] md:max-w-lg md:rounded-sheet md:shadow-pop"
    >
      <div className="flex max-h-[92dvh] flex-col md:max-h-[85dvh]">
        <div
          aria-hidden="true"
          className="mx-auto mt-2 h-1 w-9 shrink-0 rounded-full bg-line-strong md:hidden"
        />
        <header className="flex shrink-0 items-center gap-2 pt-2 pr-2 pl-5 md:pt-3">
          <h2 id={titleId} className="min-w-0 flex-1 text-xl font-semibold">
            {title}
          </h2>
          <IconButton icon="close" label="Close" disabled={busy} onClick={onClose} />
        </header>
        <div
          ref={body}
          className={`min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-5 pt-2 ${
            footer ? "pb-4" : "pb-[max(var(--safe-bottom),1.25rem)]"
          }`}
        >
          {children}
        </div>
        {footer && (
          <footer className="flex shrink-0 items-center justify-end gap-2 border-t border-line px-5 pt-3 pb-[max(var(--safe-bottom),0.75rem)] md:pb-4">
            {footer}
          </footer>
        )}
      </div>
    </dialog>
  );
}

/** The mark: two people on one curved base, the second in apricot. */
export function Logo({
  wordmark = true,
  className = "",
}: { wordmark?: boolean; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 text-pine-strong ${className}`}>
      <svg viewBox="0 0 32 32" aria-hidden="true" className="size-7 shrink-0" fill="currentColor">
        <circle cx="10" cy="9" r="6" />
        <circle cx="24" cy="12" r="4.5" fill="var(--color-peach)" />
        <path d="M1 17Q12 13 19 23Q25 17 31 19Q26 31 14 29Q4 28 1 17" />
      </svg>
      {wordmark ? (
        <span aria-label="Amicus" className="text-xl font-black leading-none tracking-tight">
          amicus
        </span>
      ) : (
        <span className="sr-only">Amicus</span>
      )}
    </span>
  );
}
