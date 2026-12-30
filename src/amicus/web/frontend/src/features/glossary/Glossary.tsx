import { useEffect, useState } from "react";
import { Icon, Kit, Logo, Segmented, inputClass, screenTitle, sectionLabel } from "../../kit";
import { EobWalkthrough } from "./EobWalkthrough";
import { GROUPS, type GroupId, SOURCES, TERMS, type TermId, termIds } from "./terms";

/** An invented out-of-network EOB, so the walkthrough works before any EOB is in the Log. */
const SAMPLE = {
  provider: "Harborline Counseling",
  network: "Out-of-network",
  billed: 18000,
  allowed: 15000,
  deductibleApplied: 0,
  planPaid: 9000,
  patientResponsibility: 9000,
} as const;

const matches = (id: TermId, q: string) => {
  if (!q) return true;
  const t = TERMS[id];
  return [t.name, ...(t.aka ?? []), t.short, t.more ?? ""].some((s) => s.toLowerCase().includes(q));
};

/** Every glossary word in plain language, searchable, with a sample EOB to walk through. */
export function Glossary({ theme }: { theme?: "light" | "dark" }) {
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState<GroupId | "all">("all");
  const q = query.trim().toLowerCase();
  const shown = termIds.filter(
    (id) => (group === "all" || TERMS[id].group === group) && matches(id, q),
  );

  // The page renders after the browser looks for the #term, so scroll to it here.
  useEffect(() => {
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (id) document.getElementById(id)?.scrollIntoView({ block: "start" });
  }, []);

  return (
    <Kit theme={theme} className="min-h-dvh">
      <div className="mx-auto max-w-3xl space-y-6 px-4 pt-[max(var(--safe-top),1rem)] pb-12 md:px-6">
        <nav className="flex items-center justify-between gap-3">
          <a href="/" aria-label="Amicus home">
            <Logo />
          </a>
          <a
            href="/"
            className="tap-44 inline-flex items-center gap-1 text-sm font-semibold text-pine-strong hover:underline"
          >
            <Icon name="left" /> Back to Amicus
          </a>
        </nav>
        <header className="space-y-2">
          <h1 className={screenTitle}>Glossary</h1>
          <p className="max-w-prose text-muted">
            The words on your bills, EOBs and plan documents, in plain language. Wherever one of
            them appears in Amicus with a dotted underline, tap it for the short version.
          </p>
        </header>

        <section className="space-y-2">
          <EobWalkthrough figures={SAMPLE} title="Read an EOB step by step" />
          <p className="text-2xs text-muted">
            An invented example: Casey's counseling session at Harborline Counseling, out of
            network. Open an expense with an EOB in the Log to walk through your own.
          </p>
        </section>

        <section aria-labelledby="terms" className="space-y-4">
          <h2 id="terms" className={sectionLabel}>
            Terms
          </h2>
          <div className="relative">
            <Icon
              name="search"
              className="pointer-events-none absolute top-1/2 left-3 size-5 -translate-y-1/2 text-faint"
            />
            <input
              type="search"
              aria-label="Search terms"
              placeholder="Search, such as deductible or copay"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className={`${inputClass} pl-10`}
            />
          </div>
          <Segmented
            legend="Show"
            hideLegend
            value={group}
            onChange={setGroup}
            options={[
              ["all", "All"],
              ...Object.entries(GROUPS).map(
                ([g, label]) => [g as GroupId, label] as [GroupId, string],
              ),
            ]}
          />
          {shown.length === 0 ? (
            <p className="text-muted">No term matches “{query.trim()}”.</p>
          ) : (
            <ul className="divide-y divide-line border-y border-line">
              {shown.map((id) => (
                <GlossaryEntry key={id} id={id} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </Kit>
  );
}

function GlossaryEntry({ id }: { id: TermId }) {
  const t = TERMS[id];
  const source = SOURCES[t.source];
  return (
    <li
      id={id}
      className="scroll-mt-4 space-y-1.5 py-4 target:-mx-3 target:rounded-2xl target:bg-pine-soft target:px-3"
    >
      <h3 className="text-label font-semibold">{t.name}</h3>
      {t.aka && <p className="text-xs text-muted">Also called {t.aka.join(", ")}</p>}
      <p className="max-w-prose">{t.short}</p>
      {t.more && <p className="max-w-prose text-muted">{t.more}</p>}
      <p className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
        {t.related && t.related.length > 0 && (
          <span>
            See also{" "}
            {t.related.map((r, i) => (
              <span key={r}>
                {i > 0 && ", "}
                <a href={`#${r}`} className="font-semibold text-pine-strong hover:underline">
                  {TERMS[r].name}
                </a>
              </span>
            ))}
          </span>
        )}
        <span>
          Source:{" "}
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
      </p>
    </li>
  );
}
