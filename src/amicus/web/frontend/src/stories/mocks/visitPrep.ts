// Synthetic data only: the people, providers, plan and amounts are invented.
import type { Visit } from "../../features/domain";
import type { VisitPrep } from "../../features/log/VisitPrep";

export const upcomingVisit: Visit = {
  id: "vis-casey-mri",
  date: "2027-01-12",
  patient: "Casey",
  summary: "Knee MRI at Example Parkway Imaging",
  note: "",
  allClaimsIn: false,
  noClaimExpected: false,
  claimIds: [],
  status: "upcoming",
  nextStep: "After the visit, add its bill or EOB here.",
  suggestedClaimIds: [],
};

/** The prep the server would give for Casey's MRI under the synthetic PPO. */
export const mriPrep: VisitPrep = {
  provider: "Example Parkway Imaging",
  plan: "Example Mutual Health Example PPO",
  sections: [
    {
      id: "network",
      title: "Network",
      status: "ok",
      headline: "Example Parkway Imaging was in network on its last claim, Oct 3, 2026.",
      details: [
        "Networks change, often at the start of a plan year. Confirm with the office and the insurer before the visit.",
      ],
      term: "network",
    },
    {
      id: "cost",
      title: "What you may owe",
      status: "unknown",
      headline: "It depends on the price: the deductible comes first.",
      details: [
        "Your plan: 20% coinsurance after the deductible for an imaging scan in network.",
        "Casey has $1,640.00 of the in network deductible left, counting only claims in the Log.",
        "You'd pay the plan's allowed amount, up to $1,640.00, before the plan shares the cost. Ask the office what it expects to charge and the insurer for the allowed amount.",
      ],
      term: null,
    },
    {
      id: "authorization",
      title: "Prior authorization",
      status: "act",
      headline: "Your SBC says an imaging scan needs prior authorization.",
      details: [
        "Your insurer's full list is longer than the SBC and goes by billing code, and Amicus can't see it. The office usually asks for approval; ask whether it has and for the reference number. Without a required approval, the plan can pay less or deny the claim.",
      ],
      term: "preauthorization",
    },
    {
      id: "referral",
      title: "Referral",
      status: "ok",
      headline: "PPO plans usually don't need a referral.",
      details: [
        "Your SBC answers “Do you need a referral to see a specialist?” near the top of its first page; Amicus doesn't read that answer yet.",
      ],
      term: "referral",
    },
  ],
  askProvider: [
    "Are you in network with Example Mutual Health Example PPO on Jan 12, 2027? Will anyone else bill for this visit, such as a lab, radiologist or anesthesiologist, and are they in network too?",
    "Which CPT or HCPCS codes do you expect to bill, and with which diagnosis code? You'll need them to ask the insurer.",
    "Does this need prior authorization? Have you asked for it, and what's the reference number?",
  ],
  askInsurer: [
    "Is Example Parkway Imaging in network for my plan on Jan 12, 2027?",
    "Do these codes need prior authorization, and has it been approved?",
    "What's the allowed amount for these codes, and how much of my deductible and out-of-pocket limit is left?",
  ],
  bring: [
    "Your insurance card and a photo ID.",
    "Any referral or prior authorization reference numbers.",
    "A list of current medications, and your questions for the provider.",
    "Your HSA or FSA card, if you'll pay with one.",
  ],
  cantKnow: [
    "Your insurer's prior authorization list, and whether a request was approved.",
    "Today's provider directory. Network status here comes from past claims.",
    "Claims still processing. Deductible progress counts only what's in the Log.",
    "The codes the office will bill, which decide the price.",
  ],
};
