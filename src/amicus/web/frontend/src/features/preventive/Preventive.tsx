import { useState } from "react";
import {
  Card,
  Field,
  Icon,
  Kit,
  Logo,
  Pill,
  Segmented,
  inputClass,
  rowClass,
  rowsClass,
  screenTitle,
  sectionLabel,
} from "../../kit";
import { Term } from "../glossary/Term";
import { type PreventiveService, SOURCES, type Sex, ageRange, servicesFor } from "./services";

function ServiceRow({ s }: { s: PreventiveService }) {
  const details = [ageRange(s), s.frequency, s.risk].filter(Boolean).join(" · ");
  return (
    <li className={rowClass}>
      <span className="min-w-0 flex-1 basis-64">
        <span className="block font-semibold">{s.name}</span>
        {details && <span className="block text-sm text-muted">{details}</span>}
        {s.note && <span className="block text-sm text-muted">{s.note}</span>}
      </span>
      {s.sex === "female" && <Pill tone="stone">Women</Pill>}
      {s.sex === "male" && <Pill tone="stone">Men</Pill>}
    </li>
  );
}

/**
 * The preventive services most plans cover at no cost, filtered by an age and
 * sex typed here. Neither is saved or sent anywhere; they only filter the list.
 */
export function Preventive({ theme }: { theme?: "light" | "dark" }) {
  const [age, setAge] = useState("");
  const [sex, setSex] = useState<Sex | "any">("any");
  const years = /^\d{1,3}$/.test(age.trim()) ? Number(age.trim()) : undefined;
  const invalid = age.trim() !== "" && (years === undefined || years > 120);
  const { everyone, ifAtRisk } = servicesFor({
    age: invalid ? undefined : years,
    sex: sex === "any" ? undefined : sex,
  });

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
          <h1 className={screenTitle}>Preventive care at no cost</h1>
          <p className="max-w-prose text-muted">
            Most plans must cover these <Term id="preventive_care">preventive services</Term>{" "}
            <Term id="network">in network</Term> with no <Term id="copayment">copayment</Term>,{" "}
            <Term id="coinsurance">coinsurance</Term> or <Term id="deductible">deductible</Term>,
            even if you haven't met the deductible. Coverage can vary by plan, so $0 isn't
            guaranteed.
          </p>
        </header>

        <section aria-labelledby="who" className="space-y-3">
          <h2 id="who" className={sectionLabel}>
            Who is it for?
          </h2>
          <div className="grid gap-3 sm:grid-cols-[10rem_1fr] sm:items-end">
            <Field label="Age" error={invalid ? "Enter an age in whole years." : undefined}>
              {(control) => (
                <input
                  {...control}
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="Any age"
                  className={inputClass}
                  value={age}
                  onChange={(e) => setAge(e.target.value)}
                />
              )}
            </Field>
            <Segmented
              legend="Sex"
              value={sex}
              onChange={setSex}
              options={[
                ["any", "Any"],
                ["female", "Female"],
                ["male", "Male"],
              ]}
            />
          </div>
          <p className="text-xs text-muted">
            Only filters this list. Amicus doesn't save it or send it anywhere.
          </p>
        </section>

        <section aria-labelledby="everyone" className="space-y-2">
          <h2 id="everyone" className={sectionLabel}>
            Recommended {years === undefined || invalid ? "by age" : `at ${years}`}
          </h2>
          {everyone.length === 0 ? (
            <p className="text-muted">Nothing on the list for that age.</p>
          ) : (
            <ul className={rowsClass}>
              {everyone.map((s) => (
                <ServiceRow key={s.id} s={s} />
              ))}
            </ul>
          )}
        </section>

        {ifAtRisk.length > 0 && (
          <section aria-labelledby="at-risk" className="space-y-2">
            <h2 id="at-risk" className={sectionLabel}>
              If your doctor says you're at higher risk
            </h2>
            <p className="max-w-prose text-sm text-muted">
              These are covered too, for the people they're recommended for. Amicus doesn't ask
              about risk; your doctor decides.
            </p>
            <ul className={rowsClass}>
              {ifAtRisk.map((s) => (
                <ServiceRow key={s.id} s={s} />
              ))}
            </ul>
          </section>
        )}

        <Card tone="pine" className="space-y-2">
          <h2 className={sectionLabel}>If a preventive visit comes with a bill</h2>
          <p className="max-w-prose text-sm">
            In network, a charge for preventive care is worth a question before you pay, and even
            after. Amicus marks it "Check before paying" in the Log.
          </p>
          <ol className="max-w-prose list-decimal space-y-1 pl-5 text-sm">
            <li>
              Look at the <Term id="eob">EOB</Term>. A{" "}
              <Term id="deductible_applied">deductible applied</Term> or a copayment on a preventive
              service is the usual sign.
            </li>
            <li>
              Ask the provider whether the visit was billed as preventive. A problem raised in the
              same visit, or a test done to check a symptom, can be billed separately.
            </li>
            <li>If it was preventive, ask them to correct and resubmit the claim.</li>
            <li>
              If the plan still charges you, call the plan or file an{" "}
              <Term id="appeal">appeal</Term>.
            </li>
          </ol>
        </Card>

        <footer className="space-y-1 text-xs text-muted">
          <p>Sources, which list the full recommendations:</p>
          <ul className="space-y-1">
            {Object.values(SOURCES).map((s) => (
              <li key={s.url}>
                <a
                  href={s.url}
                  target="_blank"
                  rel="noreferrer"
                  className="underline decoration-line-strong underline-offset-2 hover:text-ink"
                >
                  {s.label}
                </a>
              </li>
            ))}
          </ul>
        </footer>
      </div>
    </Kit>
  );
}
