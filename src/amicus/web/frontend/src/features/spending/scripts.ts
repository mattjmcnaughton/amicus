// Scripts for asking a provider's billing office to lower a bill, filled in from
// one expense. They are written here, not by a model, so nothing leaves the
// browser; the person edits and sends them. Brackets mark what only they know.
import { type Expense, money } from "../domain";

export type ScriptKind = "discount" | "itemized" | "assistance" | "plan";
export type Channel = "email" | "phone";

export const SCRIPT_KINDS: [ScriptKind, string, string][] = [
  ["discount", "Discount", "Offer to pay now, in full, for a lower amount."],
  ["itemized", "Itemized", "Ask for an itemized bill with codes, and check each line."],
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

/** The script to start from for an expense. */
export function suggestedKind(v: Expense): ScriptKind {
  return v.lifecycle.payment === "check_before_paying" ? "itemized" : "discount";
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
  const eob =
    v.lifecycle.owed != null && !selfPay
      ? `My plan's Explanation of Benefits says the patient responsibility is ${money(v.lifecycle.owed)}.`
      : "";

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
    itemized: [
      `Please send me an itemized bill for ${visit}, with the date, procedure (CPT or HCPCS) code, description and charge for each line.`,
      eob ||
        "I want to check each line before paying, since I was billed a total without the detail.",
      "Please hold the account, with no late fees or collections, until I've reviewed it.",
    ],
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
