import { Icon, Pill, rowClass, rowsClass } from "../../kit";
import { shortDate } from "../domain";
import type { ChatAction, Citation, SourceTarget } from "./types";

const KIND_LABELS: Record<Citation["kind"], string> = {
  claim: "Claim",
  visit: "Visit",
  plan: "Plan",
  provider: "Provider",
  term: "Glossary",
  document: "Document",
  web: "Web",
};

/** A web page's site, such as cms.gov, so the person sees where a fact is from. */
function site(href: string): string {
  try {
    return new URL(href).hostname.replace(/^www\./, "");
  } catch {
    return "Web";
  }
}
// Records the app has an address for; providers and documents are labels only.
const OPENABLE = new Set<Citation["kind"]>(["claim", "visit", "plan"]);

/** A due date within two weeks, or past, is honey: it is waiting on the person. */
function dueTone(due: string): "honey" | "stone" {
  const days = (new Date(`${due}T00:00:00`).getTime() - Date.now()) / 86_400_000;
  return days <= 14 ? "honey" : "stone";
}

/**
 * Under an answer: what to do next, then the records it cites as [1], [2].
 * Laid out for the 26rem panel beside the Log.
 */
export function Sources({
  citations = [],
  actions = [],
  onOpen,
}: {
  citations?: Citation[];
  actions?: ChatAction[];
  onOpen?: (target: SourceTarget) => void;
}) {
  if (!citations.length && !actions.length) return null;
  return (
    <div className="space-y-3">
      {actions.length > 0 && (
        <div>
          <h3 className="mb-1 text-2xs font-semibold text-muted">Next steps</h3>
          <ul className={rowsClass} aria-label="Next steps">
            {actions.map((a) => (
              <li key={a.label}>
                {/* The step, then the record it is for: steps for three claims can read alike. */}
                <button
                  type="button"
                  disabled={!onOpen}
                  className="-mx-2 flex min-h-11 w-[calc(100%+1rem)] items-center gap-2 rounded-xl px-2 py-2 text-left text-sm transition-colors duration-150 enabled:hover:bg-ground-deep"
                  onClick={() =>
                    onOpen?.(
                      a.kind === "chat_access"
                        ? { kind: "settings", id: "chat-access" }
                        : a.kind === "web_search"
                          ? { kind: "settings", id: "web-search" }
                          : { kind: a.record.kind, id: a.record.id },
                    )
                  }
                >
                  <span className="min-w-0 flex-1">
                    <span className="line-clamp-2 font-semibold text-pine-strong">{a.label}</span>
                    {a.kind === "next_step" && (
                      <span className="block truncate text-muted">{a.record.label}</span>
                    )}
                  </span>
                  {a.kind === "next_step" && a.due && (
                    <Pill tone={dueTone(a.due)} icon="clock">
                      Due {shortDate(a.due)}
                    </Pill>
                  )}
                  <Icon name="right" className="size-4 shrink-0 text-faint" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {citations.length > 0 && (
        <div>
          <h3 className="mb-1 text-2xs font-semibold text-muted">Sources</h3>
          <ol className={rowsClass}>
            {citations.map((c) => (
              <li key={c.n} className={`${rowClass} min-h-10 flex-nowrap text-sm`}>
                <span className="w-6 shrink-0 tabular-nums text-muted">[{c.n}]</span>
                <span className="min-w-0 flex-1">
                  {c.kind === "web" && c.href ? (
                    // A public page: a new tab, without telling the site where the link was.
                    <a
                      className="font-semibold text-pine-strong hover:underline"
                      href={c.href}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {c.label}
                    </a>
                  ) : c.href ? (
                    <a className="font-semibold text-pine-strong hover:underline" href={c.href}>
                      {c.label}
                    </a>
                  ) : OPENABLE.has(c.kind) && onOpen ? (
                    <button
                      type="button"
                      className="text-left font-semibold text-pine-strong hover:underline"
                      onClick={() => onOpen({ kind: c.kind, id: c.id })}
                    >
                      {c.label}
                    </button>
                  ) : (
                    <span className="font-semibold">{c.label}</span>
                  )}
                </span>
                {c.kind === "web" && c.href ? (
                  // A long site name gives way to the title on a phone.
                  <span className="max-w-[35%] truncate text-2xs text-muted">{site(c.href)}</span>
                ) : (
                  <span className="shrink-0 text-2xs text-muted">{KIND_LABELS[c.kind]}</span>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
