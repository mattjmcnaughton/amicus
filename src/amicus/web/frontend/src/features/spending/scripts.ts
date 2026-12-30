// Scripts for asking a provider's billing office to lower a bill, filled in from
// one expense. They are written here, not by a model, so nothing leaves the
// browser; the person edits and sends them. Brackets mark what only they know.
import { type Expense, type ServiceLine, money } from "../domain";
import { codeText } from "../log/Codes";

export type ScriptKind = "discount" | "itemized" | "codes" | "assistance" | "plan";
export type Channel = "email" | "phone";

export const SCRIPT_KINDS: [ScriptKind, string, string][] = [
  ["discount", "Discount", "Offer to pay now, in full, for a lower amount."],
  ["itemized", "Itemized", "Ask for an itemized bill with codes, and check each line."],
  [
    "codes",
    "Codes",
    "Cite each line's code, ask why it cost what it did, and ask for a coding review.",
  ],
  ["assistance", "Assistance", "Ask for the hospital's financial assistance policy."],
  ["plan", "Plan", "Ask for a payment plan with no interest."],
];

/** A prompt-pay or self-pay discount to ask for; billing offices often grant 10 to 30%. */
export const ASK_PERCENT = 20;

/** What is still owed: the balance due, or what the plan says the patient owes. */
export function balanceOf(v: Expense): number {
  if (v.lifecycle.payment === "balance_due" && v.lifecycle.amount) return v.lifecycle.amount;
  return Math.max(0, (v.lifecycle.owed ?? v.billedAmount) - v.amountPaid);
}

/** Bills worth a call: something is owed, or the bill disagrees with the EOB. */
export const negotiable = (v: Expense) =>
  v.lifecycle.payment === "balance_due" || v.lifecycle.payment === "check_before_paying";

/** Service lines that print a code the scripts can cite. */
const coded = (v: Expense) => v.serviceLines.filter((l) => codeText(l));

/**
 * The choices for an expense, four so they fit a phone: with coded lines,
 * Codes takes Itemized's place, since its script also asks for the itemized bill.
 */
export const kindsFor = (v: Expense) =>
  SCRIPT_KINDS.filter(([k]) => k !== (coded(v).length ? "itemized" : "codes"));

/** The script to start from for an expense. */
export function suggestedKind(v: Expense): ScriptKind {
  if (v.lifecycle.payment !== "check_before_paying") return "discount";
  return coded(v).length ? "codes" : "itemized";
}

const HIGH_VISIT_LEVELS = ["99204", "99205", "99214", "99215", "99284", "99285"];
const PREVENTIVE = (code: string) => code >= "99381" && code <= "99397" && code.length === 5;
const PROBLEM_VISIT = (code: string) =>
  (code >= "99202" && code <= "99205") || (code >= "99211" && code <= "99215");
const CHECKUP_DIAGNOSIS = (d: string) => d.slice(0, 3) >= "Z00" && d.slice(0, 3) <= "Z13";
const SEPARATE = ["59", "XE", "XP", "XS", "XU"];

/** One line as a billing office reads it: code, its description and charge. */
function cite(l: ServiceLine, n: number): string {
  const name = l.description || l.explanations[0]?.title || "service";
  const charge = [
    l.billedAmount != null && `billed ${money(l.billedAmount)}`,
    l.allowedAmount != null && `allowed ${money(l.allowedAmount)} by my plan`,
  ]
    .filter(Boolean)
    .join(", ");
  return `line ${n}, ${codeText(l)} (${name})${charge ? `, ${charge}` : ""}`;
}

/** Questions the codes raise: each asks the office to check the coding, never to pick a code. */
function codeQuestions(lines: ServiceLine[]): string[] {
  const asks: string[] = [];
  const n = (l: ServiceLine) => lines.indexOf(l) + 1;
  const preventive = lines.some((l) => PREVENTIVE(l.code));
  for (const l of lines) {
    if (l.modifiers.includes("25")) {
      asks.push(
        preventive
          ? `Line ${n(l)} bills a separate problem visit (modifier 25) on the same day as my preventive visit. What separate problem was treated, and do the visit notes document it?`
          : `Line ${n(l)} uses modifier 25 for a separate visit on the same day as another service. What separate problem was treated, and do the visit notes document it?`,
      );
    }
    const separate = l.modifiers.find((m) => SEPARATE.includes(m));
    if (separate) {
      asks.push(
        `Line ${n(l)} uses modifier ${separate} to bill it as a separate service. Was it separate, or part of another procedure that day and already included in its price?`,
      );
    }
    if (HIGH_VISIT_LEVELS.includes(l.code)) {
      asks.push(
        `Line ${n(l)} is billed at a high visit level (${l.code}). Which level of medical decision making, or how much time, do the visit notes document?`,
      );
    }
    if (
      PROBLEM_VISIT(l.code) &&
      l.diagnosisCodes.length &&
      l.diagnosisCodes.every(CHECKUP_DIAGNOSIS)
    ) {
      asks.push(
        `Line ${n(l)} is billed as a problem visit, but its only diagnosis codes (${l.diagnosisCodes.join(", ")}) are for a routine checkup. If this was my annual preventive visit, please check whether it was coded correctly.`,
      );
    }
    if (l.units > 1) {
      asks.push(`Line ${n(l)} is billed as ${l.units} units. What does one unit cover?`);
    }
  }
  const seen = new Map<string, number>();
  for (const l of lines) seen.set(codeText(l), (seen.get(codeText(l)) ?? 0) + 1);
  for (const [code, count] of seen) {
    if (count > 1) asks.push(`${code} appears on ${count} lines. Is one of them a duplicate?`);
  }
  return asks;
}

const longDate = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });

export function script(kind: ScriptKind, channel: Channel, v: Expense): string {
  const balance = money(balanceOf(v));
  const offer = money(Math.round((balanceOf(v) * (100 - ASK_PERCENT)) / 100));
  const selfPay = v.coverage !== "Covered";
  const visit = `${v.patient}'s visit on ${longDate(v.date)}`;
  const account = "[account number from the bill]";
  const lines = coded(v);
  const eob =
    v.lifecycle.owed != null && !selfPay
      ? `My plan's Explanation of Benefits says the patient responsibility is ${money(v.lifecycle.owed)}.`
      : "";

  const itemized = [
    `Please send me an itemized bill for ${visit}, with the date, procedure (CPT or HCPCS) code, modifiers, diagnosis codes, description and charge for each line.`,
    eob ||
      "I want to check each line before paying, since I was billed a total without the detail.",
    "Please hold the account, with no late fees or collections, until I've reviewed it.",
  ];
  const asks: Record<ScriptKind, string[]> = {
    discount: selfPay
      ? [
          `I'm paying for ${visit} myself, without insurance, and the balance is ${balance}.`,
          `Do you offer a self-pay or cash-price discount? If I pay today, in full, would you accept ${offer}, about ${ASK_PERCENT}% less?`,
          "If I received a Good Faith Estimate before the visit and this bill is $400 or more above it, I would also like to discuss that.",
        ]
      : [
          `I have a balance of ${balance} for ${visit}.`,
          `I'd like to pay it in full today. Would you accept ${offer}, about ${ASK_PERCENT}% less, as a prompt-pay discount?`,
        ],
    itemized,
    codes: lines.length
      ? [
          `I'm reviewing the bill for ${visit} and have questions about how it was coded. It lists ${lines.map((l, i) => cite(l, i + 1)).join("; ")}.`,
          "Could you explain why each line cost what it did, and which part of the visit notes supports each code? If my bill doesn't show each line's code and charge, please send an itemized bill too.",
          ...codeQuestions(lines),
          "If a code doesn't match the care documented in the notes, please correct it and send a corrected claim to my plan. I'm asking for the codes to match the care I received, not for a different code to get coverage.",
          "Please hold the account, with no late fees or collections, while you review it.",
        ]
      : itemized,
    assistance: [
      `I have a balance of ${balance} for ${visit}.`,
      "Do you have a financial assistance or charity care policy? Nonprofit hospitals are required to have one. Please send me the policy and the application.",
      "Please pause billing while my application is reviewed.",
    ],
    plan: [
      `I have a balance of ${balance} for ${visit}.`,
      "I can't pay it all at once. Can we set up a payment plan with no interest or fees? I can pay [amount] a month.",
      "Please confirm the plan in writing and keep the account out of collections while I pay.",
    ],
  };

  if (channel === "email") {
    const subject: Record<ScriptKind, string> = {
      discount: `Discount request, account ${account}`,
      itemized: `Itemized bill request, account ${account}`,
      codes: `Coding review request, account ${account}`,
      assistance: `Financial assistance request, account ${account}`,
      plan: `Payment plan request, account ${account}`,
    };
    return [
      `Subject: ${subject[kind]}`,
      "",
      `Hello ${v.provider} billing office,`,
      "",
      asks[kind].join(" "),
      "",
      "Thank you. Please reply to this email or call me at [phone number].",
      "",
      "[Your name]",
    ].join("\n");
  }
  return [
    `Call ${v.provider}'s billing office. Have the bill and ${account} ready, and note who you spoke to and when.`,
    "",
    `"Hi, I'm calling about ${visit}. The account number is ${account}."`,
    ...asks[kind].map((line) => `"${line}"`),
    "",
    kind === "discount"
      ? `If they say no: "Is there a supervisor or a financial counselor who can approve a discount?"`
      : `Before you hang up: "Can you note this on the account and send it to me in writing?"`,
  ].join("\n");
}
