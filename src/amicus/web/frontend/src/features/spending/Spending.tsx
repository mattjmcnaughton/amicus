import { useQuery } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import {
  Button,
  Card,
  Empty,
  Notice,
  Pill,
  Segmented,
  Sheet,
  Skeleton,
  inputClass,
  screenTitle,
  sectionLabel,
} from "../../kit";
import { getSpending } from "../api";
import { type Expense, money, shortDate } from "../domain";
import {
  type Channel,
  SCRIPT_KINDS,
  type ScriptKind,
  balanceOf,
  kindsFor,
  negotiable,
  script,
  suggestedKind,
} from "./scripts";
import type { Benchmark, Measure, SpendingSeries, SpendingSummary } from "./types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// One colour per person, in the order their initials take (kit Avatar); the family is ink.
const COLOURS = [
  "var(--color-pine)",
  "var(--color-peach)",
  "var(--color-honey)",
  "var(--color-plum)",
];
// A bar's edge, darker than its fill, so a pale fill still stands 3:1 off the page.
const edgeOf = (fill: string) => `color-mix(in srgb, ${fill} 55%, var(--color-ink))`;
const dot = (fill: string) => ({ background: fill, boxShadow: `inset 0 0 0 1px ${edgeOf(fill)}` });
const colour = (i: number) => COLOURS[i % COLOURS.length];
const EVERYONE = "Everyone";
const sum = (xs: number[]) => xs.reduce((s, x) => s + x, 0);
const rankOf = (s: SpendingSeries, m: Measure) =>
  m === "total" ? s.total_rank : s.out_of_pocket_rank;
const dollars = (cents: number) =>
  `$${Math.round(cents / 100).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
// Axis labels stay short, such as $20K, so they fit the margin.
const axisDollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** "More than about 62% of US families of 3 spend in a year", or why there is no rank. */
export function rankText(rank: number | null, label: string) {
  if (rank === null) return "Nothing spent yet";
  if (rank >= 99) return `More than 99% of US ${label} spend in a year`;
  if (rank < 1) return `Less than almost all US ${label} spend in a year`;
  return `More than about ${rank}% of US ${label} spend in a year`;
}

interface Props {
  summary: SpendingSummary;
  onYear: (year: number) => void;
  /** The Entity's expenses, for the bills worth negotiating. */
  expenses: Expense[];
}

/**
 * What each person and the family spent this year, month by month, beside how
 * much people across the US spend in a year; and scripts for lowering a bill.
 */
export function Spending({ summary, onYear, expenses }: Props) {
  const [measure, setMeasure] = useState<Measure>("out_of_pocket");
  const [who, setWho] = useState(EVERYONE);
  const [scriptFor, setScriptFor] = useState<Expense>();

  const family = summary.family;
  const selected =
    (who === EVERYONE ? family : summary.people.find((p) => p.name === who)) ??
    family ??
    summary.people[0];
  const isFamily = selected === family && family !== null;
  const benchmark = (isFamily ? summary.family_benchmark : null) ?? summary.person_benchmark;
  const months = selected ? selected[measure] : Array(12).fill(0);
  const year = sum(months);
  const elapsed = Math.max(1, summary.months_elapsed);
  const rank = selected ? rankOf(selected, measure) : null;
  const partial = summary.months_elapsed > 0 && summary.months_elapsed < 12;
  const bills = expenses.filter(negotiable);
  const nothing = summary.people.every((p) => sum(p.total) === 0);

  return (
    <div className="mx-auto max-w-3xl space-y-8 px-4 pt-4 pb-10 md:px-8 md:pt-8">
      <div className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h1 className={screenTitle}>Spending</h1>
          <Segmented
            legend="Year"
            hideLegend
            value={String(summary.year)}
            options={summary.years.slice(0, 4).map((y) => [String(y), String(y)])}
            onChange={(y) => onYear(Number(y))}
          />
        </div>
        <Segmented
          legend="Count"
          hideLegend
          value={measure}
          options={[
            ["out_of_pocket", "Out of pocket"],
            ["total", "Total cost of care"],
          ]}
          onChange={setMeasure}
        />
        <p className="text-sm text-muted">
          {measure === "out_of_pocket"
            ? "What left your pocket, HSA and FSA money included, less insurance reimbursements. Premiums are left out."
            : "What you paid plus what the plan paid: the cost of the care. Premiums are left out."}
        </p>
      </div>

      {nothing ? (
        <Empty icon="log" title={`No spending in ${summary.year} yet`}>
          Expenses in the Log show up here by month and person, beside what people across the US
          spend in a year.
        </Empty>
      ) : (
        <>
          {summary.people.length > 1 && (
            <Segmented
              legend="Whose spending"
              hideLegend
              value={who}
              options={[
                [EVERYONE, EVERYONE],
                ...summary.people.map((p): [string, string] => [p.name, p.name]),
              ]}
              onChange={setWho}
            />
          )}

          <Card className="space-y-3">
            <p className="text-sm text-muted">
              {selected?.name === EVERYONE ? "Everyone" : selected?.name}, {summary.year}
              {partial ? " so far" : ""}
            </p>
            <p className="text-3xl font-semibold tracking-tight">{money(year)}</p>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <dt className="text-muted">Average month</dt>
                <dd className="font-semibold">{money(Math.round(year / elapsed))}</dd>
              </div>
              <div>
                <dt className="text-muted">Highest month</dt>
                <dd className="font-semibold">
                  {year
                    ? `${money(Math.max(...months))} in ${MONTHS[months.indexOf(Math.max(...months))]}`
                    : "None yet"}
                </dd>
              </div>
            </dl>
            <p className="flex flex-wrap items-center gap-2 text-sm">
              <Pill tone="sky">{rankText(rank, benchmark.label)}</Pill>
              {partial && <span className="text-muted">So far; the year isn't over.</span>}
            </p>
          </Card>

          {measure === "total" && summary.waiting_for_eob > 0 && (
            <Notice tone="honey">
              {summary.waiting_for_eob === 1
                ? "One expense this year has no EOB yet, so the total leaves out what the plan paid for it."
                : `${summary.waiting_for_eob} expenses this year have no EOB yet, so the total leaves out what the plan paid for them.`}
            </Notice>
          )}

          <section className="space-y-3">
            <h2 className={sectionLabel}>By month</h2>
            <MonthBars
              series={isFamily ? summary.people : selected ? [selected] : []}
              colours={
                isFamily
                  ? summary.people.map((_, i) => colour(i))
                  : [colour(Math.max(0, summary.people.indexOf(selected as SpendingSeries)))]
              }
              measure={measure}
            />
          </section>

          <section className="space-y-3">
            <h2 className={sectionLabel}>Over the year, beside the US</h2>
            <p className="text-sm text-muted">
              Your running total against what US {benchmark.label} spent in a whole year: half spent
              less than the median, and nine in ten less than the 90th percentile.
            </p>
            <YearLine
              months={months}
              elapsed={summary.months_elapsed}
              benchmark={benchmark}
              measure={measure}
            />
          </section>

          <section className="space-y-2">
            <h2 className={sectionLabel}>Each person</h2>
            <ul className="divide-y divide-line border-y border-line">
              {[...summary.people, ...(family ? [family] : [])].map((p) => {
                const total = sum(p[measure]);
                const isEveryone = p === family;
                const i = summary.people.indexOf(p);
                return (
                  <li key={p.name} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">
                    <span
                      aria-hidden="true"
                      className="size-2.5 shrink-0 rounded-full"
                      style={isEveryone ? { background: "var(--color-ink)" } : dot(colour(i))}
                    />
                    <span className="min-w-0 flex-1 font-semibold">{p.name}</span>
                    <span className="text-sm text-muted">
                      {money(Math.round(total / elapsed))} a month
                    </span>
                    <span className="w-28 text-right font-semibold">{money(total)}</span>
                    <span className="basis-full pl-[1.375rem] text-xs text-muted">
                      {rankText(
                        rankOf(p, measure),
                        isEveryone && summary.family_benchmark
                          ? summary.family_benchmark.label
                          : summary.person_benchmark.label,
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
            <p className="text-xs text-muted">
              National figures:{" "}
              <a className="underline" href={summary.source_url} target="_blank" rel="noreferrer">
                {summary.source}
              </a>
              , in {summary.source_year} dollars, for all ages, with dental and vision. Families are
              ranked against families of the same size.
            </p>
          </section>
        </>
      )}

      <section className="space-y-3">
        <div className="space-y-1">
          <h2 className={sectionLabel}>Lower a bill</h2>
          <p className="text-sm text-muted">
            Billing offices often take less if you ask: for paying now, for paying without
            insurance, or under a hospital's financial assistance policy. Amicus drafts the email or
            call; you edit and send it.
          </p>
        </div>
        {bills.length === 0 ? (
          <Empty icon="check" title="Nothing owed right now">
            When a bill comes in with a balance, it shows here with a script to ask for less.
          </Empty>
        ) : (
          <ul className="divide-y divide-line border-y border-line">
            {bills.map((v) => (
              <li key={v.id} className="flex items-center gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold">{v.provider}</p>
                  <p className="text-sm text-muted">
                    {shortDate(v.date)} · {v.patient} · {money(balanceOf(v))}
                    {v.lifecycle.payment === "check_before_paying"
                      ? " · check before paying"
                      : " owed"}
                  </p>
                </div>
                <Button variant="ghost" icon="document" onClick={() => setScriptFor(v)}>
                  Get a script
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <h2 className={sectionLabel}>More ways to save</h2>
        <ComingSoon title="Prescription prices">
          Compare what a prescription costs with your plan, with GoodRx and at Cost Plus Drugs.
        </ComingSoon>
        <ComingSoon title="HSA: reimburse now or later">
          See whether to take an HSA distribution now or leave the money invested and reimburse
          yourself later with the receipt.
        </ComingSoon>
      </section>

      {scriptFor && <ScriptSheet expense={scriptFor} onClose={() => setScriptFor(undefined)} />}
    </div>
  );
}

/** The Spending screen on the API, one year at a time. */
export function LiveSpending({ entityId, expenses }: { entityId: string; expenses: Expense[] }) {
  const [year, setYear] = useState<number>();
  const summary = useQuery({
    queryKey: ["spending", entityId, year],
    queryFn: () => getSpending(entityId, year),
    placeholderData: (previous) => previous,
  });
  if (summary.data) return <Spending summary={summary.data} onYear={setYear} expenses={expenses} />;
  return (
    <div className="mx-auto max-w-3xl space-y-4 px-4 pt-4 md:px-8 md:pt-8">
      <h1 className={screenTitle}>Spending</h1>
      {summary.isError ? (
        <Notice>Spending could not be loaded. Try again.</Notice>
      ) : (
        <Skeleton rows={4} />
      )}
    </div>
  );
}

function ComingSoon({ title, children }: { title: string; children: string }) {
  return (
    <Card tone="stone" className="space-y-1">
      <p className="flex items-center gap-2 font-semibold">
        {title} <Pill dashed>Coming soon</Pill>
      </p>
      <p className="text-sm text-muted">{children}</p>
    </Card>
  );
}

/**
 * A chart is drawn at the width it has, not scaled to it, so its labels are the
 * same 12 px on a phone and a wide screen. 480 until it has been measured.
 */
function useChartWidth() {
  const ref = useRef<SVGSVGElement>(null);
  const [width, setWidth] = useState(480);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width > 0) setWidth(Math.round(entry.contentRect.width));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}
const CHART_H = 180;
const PAD = { left: 48, right: 6, top: 8, bottom: 22 };

/** Rounded steps for an axis that starts at zero. */
function niceMax(cents: number) {
  if (cents <= 0) return 10000;
  const step = 10 ** Math.floor(Math.log10(cents));
  return Math.ceil(cents / step) * step;
}

function MonthBars({
  series,
  colours,
  measure,
}: { series: SpendingSeries[]; colours: string[]; measure: Measure }) {
  const totals = MONTHS.map((_, m) => sum(series.map((s) => s[measure][m])));
  const top = niceMax(Math.max(...totals));
  const [chart, chartW] = useChartWidth();
  const plotH = CHART_H - PAD.top - PAD.bottom;
  const slot = (chartW - PAD.left - PAD.right) / 12;
  const y = (cents: number) => PAD.top + plotH - (cents / top) * plotH;
  return (
    <figure>
      <svg
        ref={chart}
        viewBox={`0 0 ${chartW} ${CHART_H}`}
        height={CHART_H}
        className="w-full"
        role="img"
        aria-labelledby="spending-bars"
      >
        <title id="spending-bars">
          {MONTHS.flatMap((name, m) => (totals[m] ? [`${name} ${money(totals[m])}`] : [])).join(
            ", ",
          ) || "Nothing spent this year"}
        </title>
        <Axis top={top} y={y} chartW={chartW} />
        {MONTHS.map((name, m) => {
          let base = 0;
          return (
            <g key={name}>
              {series.map((s, i) => {
                const v = s[measure][m];
                if (!v) return null;
                const rect = (
                  <rect
                    key={s.name}
                    x={PAD.left + m * slot + slot * 0.2}
                    width={slot * 0.6}
                    y={y(base + v)}
                    height={y(base) - y(base + v)}
                    rx={2}
                    fill={colours[i]}
                    stroke={edgeOf(colours[i])}
                  />
                );
                base += v;
                return rect;
              })}
              <text
                x={PAD.left + m * slot + slot / 2}
                y={CHART_H - 6}
                textAnchor="middle"
                className="fill-muted text-[12px]"
              >
                {name}
              </text>
            </g>
          );
        })}
      </svg>
      {series.length > 1 && (
        <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          {series.map((s, i) => (
            <span key={s.name} className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className="size-2.5 rounded-full" style={dot(colours[i])} />
              {s.name}
            </span>
          ))}
        </figcaption>
      )}
    </figure>
  );
}

function Axis({ top, y, chartW }: { top: number; y: (c: number) => number; chartW: number }) {
  return (
    <>
      {[0, 0.5, 1].map((f) => (
        <g key={f}>
          <line
            x1={PAD.left}
            x2={chartW - PAD.right}
            y1={y(top * f)}
            y2={y(top * f)}
            stroke="var(--color-line)"
          />
          <text
            x={PAD.left - 6}
            y={y(top * f) + 4}
            textAnchor="end"
            className="fill-muted text-[12px]"
          >
            {axisDollars.format((top * f) / 100)}
          </text>
        </g>
      ))}
    </>
  );
}

const MARKS: [number, string][] = [
  [50, "Median"],
  [75, "75th"],
  [90, "90th"],
];

function YearLine({
  months,
  elapsed,
  benchmark,
  measure,
}: { months: number[]; elapsed: number; benchmark: Benchmark; measure: Measure }) {
  const shown = Math.max(1, elapsed);
  const running: number[] = [];
  for (const v of months.slice(0, shown)) running.push((running[running.length - 1] ?? 0) + v);
  const last = running[running.length - 1] ?? 0;
  const marks = MARKS.map(([p, label]): [number, string] => [
    benchmark[measure].percentiles[p],
    label,
  ]);
  const top = niceMax(Math.max(last, ...marks.map(([v]) => v)));
  const [chart, chartW] = useChartWidth();
  const plotH = CHART_H - PAD.top - PAD.bottom;
  const slot = (chartW - PAD.left - PAD.right) / 12;
  const y = (cents: number) => PAD.top + plotH - (cents / top) * plotH;
  const x = (m: number) => PAD.left + (m + 1) * slot;
  const path = running.map((v, m) => `${m ? "L" : "M"}${x(m)},${y(v)}`).join(" ");
  return (
    <svg
      ref={chart}
      viewBox={`0 0 ${chartW} ${CHART_H}`}
      height={CHART_H}
      className="w-full"
      role="img"
      aria-labelledby="spending-line"
    >
      <title id="spending-line">
        {`Running total ${money(last)}. In a year, US ${benchmark.label}: ${marks.map(([v, l]) => `${l} ${money(v)}`).join(", ")}.`}
      </title>
      <Axis top={top} y={y} chartW={chartW} />
      {marks.map(([v, label]) => (
        <g key={label}>
          <line
            x1={PAD.left}
            x2={chartW - PAD.right}
            y1={y(v)}
            y2={y(v)}
            stroke="var(--color-muted)"
            strokeDasharray="4 4"
          />
          {/* At the left, where the running total starts low, so the line rarely crosses it. */}
          <text x={PAD.left + 4} y={y(v) - 4} className="fill-muted text-[12px]">
            {label} {dollars(v)}
          </text>
        </g>
      ))}
      <path
        d={`M${PAD.left},${y(0)} ${path.replace(/^M/, "L")}`}
        fill="none"
        stroke="var(--color-pine)"
        strokeWidth={2.5}
        strokeLinejoin="round"
      />
      {running.length > 0 && (
        <circle cx={x(running.length - 1)} cy={y(last)} r={4} fill="var(--color-pine)" />
      )}
      {MONTHS.map((name, m) => (
        <text
          key={name}
          x={x(m) - slot / 2}
          y={CHART_H - 6}
          textAnchor="middle"
          className="fill-muted text-[12px]"
        >
          {name}
        </text>
      ))}
    </svg>
  );
}

function ScriptSheet({ expense, onClose }: { expense: Expense; onClose: () => void }) {
  const [kind, setKind] = useState<ScriptKind>(suggestedKind(expense));
  const [channel, setChannel] = useState<Channel>("email");
  const [text, setText] = useState(() => script(kind, channel, expense));
  const [copied, setCopied] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const pick = (k: ScriptKind, c: Channel) => {
    setKind(k);
    setChannel(c);
    setText(script(k, c, expense));
    setCopied(false);
  };
  return (
    <Sheet
      title={`Lower the ${expense.provider} bill`}
      onClose={onClose}
      footer={
        <Button
          variant="primary"
          icon={copied ? "check" : "document"}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(text);
              setCopied(true);
            } catch {
              // No clipboard access: select the script so it can be copied by hand.
              box.current?.select();
            }
          }}
        >
          {copied ? "Copied" : "Copy"}
        </Button>
      }
    >
      <Segmented
        legend="Ask for"
        value={kind}
        options={kindsFor(expense).map(([k, label]): [ScriptKind, string] => [k, label])}
        onChange={(k) => pick(k, channel)}
      />
      <p className="text-sm text-muted">{SCRIPT_KINDS.find(([k]) => k === kind)?.[2]}</p>
      <Segmented
        legend="By"
        value={channel}
        options={[
          ["email", "Email"],
          ["phone", "Phone"],
        ]}
        onChange={(c) => pick(kind, c)}
      />
      <label className="block space-y-1.5">
        <span className="block text-sm font-semibold">Script</span>
        <textarea
          ref={box}
          className={`${inputClass} min-h-72 py-2 font-[inherit] text-sm leading-relaxed`}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setCopied(false);
          }}
        />
      </label>
      <p className="text-xs text-muted">Fill in what's in brackets. Nothing is sent from Amicus.</p>
    </Sheet>
  );
}
