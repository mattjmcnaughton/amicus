import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { SOURCES, TERMS, type TermId, termHref } from "./terms";

// How long a pointer may rest on a term before its tip opens, and may be away
// from both the term and its tip before it closes.
const HOVER_OPEN_MS = 250;
const HOVER_CLOSE_MS = 200;

/**
 * A glossary word in a label or sentence: dotted underline, and a short plain
 * definition on tap, click, Enter or hover. It opens in the top layer as an
 * auto popover, so a tap elsewhere or Escape closes it, and it shows above
 * sheets. `children` defaults to the term's name.
 */
export function Term({ id, children }: { id: TermId; children?: ReactNode }) {
  const term = TERMS[id];
  const tipId = useId();
  const button = useRef<HTMLButtonElement>(null);
  const tip = useRef<HTMLSpanElement>(null);
  const timer = useRef<number>(undefined);
  const [open, setOpen] = useState(false);
  const isOpen = useRef(false);
  // Opened by a resting pointer, so leaving closes it; a click keeps it open.
  const byHover = useRef(false);

  const place = () => {
    const b = button.current?.getBoundingClientRect();
    const t = tip.current;
    if (!b || !t) return;
    const gap = 6;
    const w = t.offsetWidth;
    const h = t.offsetHeight;
    const left = Math.max(8, Math.min(b.left, window.innerWidth - w - 8));
    const below = b.bottom + gap;
    const top = below + h > window.innerHeight - 8 && b.top - gap - h > 8 ? b.top - gap - h : below;
    t.style.left = `${left}px`;
    t.style.top = `${top}px`;
  };

  const show = (hover: boolean) => {
    window.clearTimeout(timer.current);
    byHover.current = hover;
    if (!isOpen.current) {
      isOpen.current = true;
      tip.current?.showPopover();
    }
    place();
  };
  const hide = () => {
    window.clearTimeout(timer.current);
    if (isOpen.current) {
      isOpen.current = false;
      tip.current?.hidePopover();
    }
  };

  // The popover's own toggle event is the one truth: light dismiss and Escape
  // close it without going through hide().
  useEffect(() => {
    const t = tip.current;
    if (!t) return;
    const onToggle = (e: Event) => {
      isOpen.current = (e as ToggleEvent).newState === "open";
      setOpen(isOpen.current);
    };
    t.addEventListener("toggle", onToggle);
    return () => t.removeEventListener("toggle", onToggle);
  }, []);

  // A fixed tip would drift from its term on scroll, so scrolling closes it.
  // biome-ignore lint/correctness/useExhaustiveDependencies: hide only reads refs
  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => {
      if (!(e.target instanceof Node && tip.current?.contains(e.target))) hide();
    };
    window.addEventListener("scroll", close, true);
    window.addEventListener("resize", close);
    return () => {
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
    };
  }, [open]);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const hoverIn = (e: React.PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    window.clearTimeout(timer.current);
    if (!isOpen.current) timer.current = window.setTimeout(() => show(true), HOVER_OPEN_MS);
  };
  const hoverOut = (e: React.PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    window.clearTimeout(timer.current);
    if (byHover.current) timer.current = window.setTimeout(hide, HOVER_CLOSE_MS);
  };

  const source = SOURCES[term.source];
  return (
    <>
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        aria-controls={tipId}
        // Naming the tip as this button's target keeps a tap on the button from
        // light-dismissing it; the click itself is handled here, not natively.
        popoverTarget={tipId}
        onClick={(e) => {
          e.preventDefault();
          if (isOpen.current && !byHover.current) hide();
          else show(false);
        }}
        onPointerEnter={hoverIn}
        onPointerLeave={hoverOut}
        className={`inline cursor-help p-0 text-left align-baseline font-[inherit] [letter-spacing:inherit] [text-transform:inherit] underline decoration-dotted decoration-1 underline-offset-[0.2em] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-pine ${
          open
            ? "text-pine-strong decoration-pine"
            : "text-inherit decoration-faint hover:decoration-pine"
        }`}
      >
        {children ?? term.name}
      </button>
      <span
        ref={tip}
        id={tipId}
        popover="auto"
        onPointerEnter={hoverIn}
        onPointerLeave={hoverOut}
        className="m-0 w-max max-w-[min(20rem,calc(100vw-1rem))] rounded-2xl bg-card p-3 text-left text-sm font-normal normal-case tracking-normal text-ink shadow-pop [inset:auto]"
      >
        <span className="block">
          <span className="font-semibold">{term.name}.</span> {term.short}
        </span>
        <span className="mt-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-2xs text-muted">
          <span>
            {source.url ? (
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer"
                className="underline decoration-line-strong underline-offset-2 hover:text-ink"
              >
                {source.label}
              </a>
            ) : (
              source.label
            )}
          </span>
          <a
            href={termHref(id)}
            className="font-semibold text-pine-strong underline-offset-2 hover:underline"
          >
            More in the glossary
          </a>
        </span>
      </span>
    </>
  );
}
