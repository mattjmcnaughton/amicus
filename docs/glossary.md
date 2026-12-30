# Glossary

Amicus names things the way health plans, EOBs and the IRS do, so the app also
teaches the vocabulary. Sources:

- **CMS**: Glossary of Health Coverage and Medical Terms (the SBC uniform
  glossary), https://www.cms.gov/files/document/uniform-glossary-english-060723.pdf
  and https://www.healthcare.gov/sbc-glossary
- **X12/CMS remittance**: claim adjustment group code PR "Patient
  Responsibility", Medicare Claims Processing Manual ch. 22 §60.1,
  https://www.cms.gov/regulations-and-guidance/guidance/manuals/downloads/clm104c22.pdf
- **IRS 969**: HSAs and other tax-favored health plans, https://www.irs.gov/publications/p969
- **IRS 502**: Medical and dental expenses, https://www.irs.gov/publications/p502

The plain-language definitions people see in the app (term tips, the `/glossary`
page and the chat agent's `explain_term`) live in
`src/amicus/web/frontend/src/features/glossary/terms.json`. Keep their names in
step with this file. Wrap a glossary word in the UI with `<Term id="...">`.

## Visit

One patient's care on one occasion (an encounter). One visit can bring several
claims, one per provider that bills: the clinic, a lab, an anesthesiologist.
Fields: `date`, `patient`, `summary`, `note`, `all_claims_in` (every claim has
arrived) and `no_claim_expected` (nothing goes to the plan).

Either side can be missing for a while:

- **Needs a visit:** an expense (often from an EOB) without a visit. Amicus
  suggests visits for the same patient within 14 days, nearest first. Chat links
  an EOB by itself only when exactly one visit has the same patient and date.
- **No EOB yet:** a visit with no decided claim. It lists unlinked expenses
  that may belong to it. A visit whose claims all have EOBs still waits 60 days
  for late claims unless marked all claims in.

## Provider

Who gave the care (CMS "Provider"), one shared record per Entity that every
expense from it points to. Fields: `name`, `kind` (`facility`, `professional`,
`lab`, `pharmacy` or `other`), `npi` (National Provider Identifier) and `note`.
Network status is on the expense, since it depends on the plan and date.

## Expense

One medical expense (IRS 502), including self-paid ones: one provider's charge
for a visit. A **claim** (CMS) is the request to the plan; its record holds the
number and status.

| Field | Meaning | Source |
| --- | --- | --- |
| `date` (Date of service) | When the care was given | EOB |
| `patient` | Who received the care | EOB |
| `provider` | Who gave the care: the provider record's name | CMS "Provider" |
| `visit_id` | The visit this claim belongs to; empty while it needs one | |
| `type` (Service) | Short description of the service | EOB |
| `category` | The SBC row the service falls under | CMS SBC |
| `coverage` | `covered`, `self_pay`, or `excluded` (CMS "Excluded Services") | CMS |
| `network_status` | `in` or `out` of network; empty when not covered | CMS "Network", "Out-of-network Provider" |
| `billed_amount` | What the provider charged | CMS "Balance Billing" ("billed amount") |
| `allowed_amount` | The most the plan pays for the service | CMS "Allowed Amount" |
| `plan_paid` | What the plan paid | EOB |
| `deductible_applied` | Part of the allowed amount applied to the deductible | CMS "Deductible" |
| `patient_responsibility` | What the plan says the patient owes ("You owe") | X12 group code PR |
| `amount_paid` | What actually left your pocket | IRS 502 ("amounts paid") |
| `payment_method` | Card, cash, HSA, FSA or insurance | |
| `qualified_medical_expense` | Whether an HSA or FSA may pay it back | IRS 502 |

## Claim

The request to the plan for payment for an expense (CMS "Claim"), one per
expense for now. An EOB means the plan **processed** (adjudicated) it.

| Field | Meaning | Source |
| --- | --- | --- |
| `status` | `not_submitted`, `submitted`, `processed`, `denied` or `appealed` | CMS "Claim", "Appeal" |
| `claim_number` | The plan's number for the claim | EOB |
| `filed_by` | `provider` (usual in network) or `member` (often out of network) | |
| `submitted_on` / `processed_on` | When it was sent and when the plan decided it | EOB |
| `denial_reason` | Why the plan denied it | EOB |

## Service line

A billable service inside a claim (X12 837 loop 2400, 835 loop 2110):
`description`, `date`, `units`, the same amounts as the expense, per line, and
the codes the bill or EOB printed for it, each in its own field:

| Field | Code set | Example | Who maintains it |
| ----- | -------- | ------- | ---------------- |
| `code` | CPT (HCPCS Level I) or HCPCS Level II procedure code | 99214, J1100 | AMA; CMS |
| `modifiers` | Up to four two-character modifiers | 25, XS | AMA (numeric); CMS (letters) |
| `revenue_code` | UB-04 revenue code on a facility bill | 0450 | NUBC (AHA) |
| `diagnosis_codes` | ICD-10-CM, with the dot | Z00.00 | CMS and CDC |
| `place_of_service` | CMS place of service | 11 | CMS |

Reading a document copies codes exactly as printed and never infers one.
`services/billing_codes.py` explains each code in plain language, with what it
can mean for the charge, for the Log, chat, MCP (`explain_billing_code`) and
the Codes script in Lower a bill.

What Amicus may show:

- HCPCS Level II codes and modifiers, ICD-10-CM and place of service are US
  Government works. Their official descriptions ship in
  `services/hcpcs_2027.json` and `services/icd10cm_2027.tsv.gz`, built from
  checksum-pinned CMS files by `scripts/billing_code_tables.py`.
- CPT descriptors and numeric modifiers are copyrighted by the AMA, and revenue
  code descriptions by the NUBC. Amicus ships none of their text: it names the
  code range in its own words ("Office or outpatient visit, established patient,
  level 4 of 5") and shows the description the person's own document printed.
  CDT dental (D) codes are the ADA's and get the same treatment.
- Explanations help a person ask the provider to check codes against the visit
  notes and correct errors (upcoding, unbundling, a preventive visit billed as
  diagnostic). They never suggest choosing a code to get coverage, which can be
  insurance fraud.

## Payment

Money that left your pocket on one date, split across the expenses it paid
(**allocations**). `confirmation_id` (a card or HSA transaction ID) or
`proof_document_id` (a receipt) make it proof of payment.

## Where an expense stands

The server works out four statuses for every expense, plus one next step
(`services/lifecycle.py`). Without a recorded claim, the claim status is
inferred: an EOB or plan paid figure means processed, out-of-network care means
not submitted, and other covered care means submitted by the provider.

- **Claim:** the statuses above, or `no_claim` for self-pay and excluded care.
- **Payment:** patient responsibility (or the billed amount for self-pay)
  compared with amount paid, net of insurance reimbursements: wait for EOB,
  balance due, check before paying (in-network preventive care with a charge),
  paid, nothing owed, overpaid, or on hold while denied.
- **Proof:** not needed (nothing paid), missing, or confirmed when a receipt,
  or payments with proof, cover the amount paid ("Paid, confirmed" versus
  "Paid, no proof yet").
- **Reimbursement:** not eligible, insurance first, eligible once paid, missing
  document (no bill, receipt or EOB), ready, submitted (pending), partly
  received or received.

## Reimbursement

Money paid back for an expense, linked to it. By source: an **HSA
distribution** (IRS 969, "Distributions From an HSA"), an **FSA
reimbursement** (IRS 969), or an **insurance reimbursement** (IRS 502). Fields:
`date`, `source`, `amount`, `pending`.

## Plan

| Field | Meaning | Source |
| --- | --- | --- |
| `payer`, `name`, `plan_type` | Insurer, plan name, HMO/PPO/EPO/POS | CMS "Plan" |
| `hdhp` | An HSA-qualified high deductible health plan | IRS 969 |
| `coverage_tier` | `self_only`, `self_plus_one` or `family` | IRS 969 "self-only coverage" |
| `coverage_period_start`, `coverage_period_end` | Usually one year | CMS "Deductible", "Out-of-pocket Limit" |
| `covered_members` | Who the plan covers | |
| `group_number` | Employer group number | SBC/ID card |
| `oon_basis` | How out-of-network allowed amounts are set: `% of Medicare`, `ucr`, plan allowed | CMS "UCR" |
| `balance_billing_note` | What out-of-network providers may bill above the allowed amount | CMS "Balance Billing" |
| `fsa_plan_year_end` | Last day of the health FSA's plan year, entered by hand | IRS 969 "Flexible Spending Arrangements" |
| `fsa_grace_period_end` | End of the optional grace period (up to 2½ months) in which new expenses still use last year's FSA money | IRS 969 "Balance in an FSA" |
| `fsa_run_out_date` | Last day to submit claims for the plan year, set by the employer's plan | Employer's FSA plan document |

**Accumulators** track a `deductible` or an `oop_limit` (CMS "Out-of-pocket
Limit"), per network tier, `individual` or `family`. A family amount is
`embedded` (each person also has an individual amount, IRS 969) or
`aggregate`.

**Cost sharing** (CMS) per network tier and SBC category: `copayment`,
`coinsurance_pct`, `deductible_applies`, `preauthorization` (CMS; also "prior
authorization"), `excluded`.

**Deadlines**: `claim_filing_limit` (the plan's timely filing limit; X12 reason
code 29 "The time limit for filing has expired"), `internal_appeal` (CMS
"Appeal") and `external_review`.

## Visit prep

Before an upcoming visit, Amicus shows what to sort out (`services/visit_prep.py`):

- **Prior authorization**: CMS calls it "Preauthorization"; the screens say
  "prior authorization", the more common name. Amicus reads only the SBC's
  `preauthorization` flag and limitations note per category; the insurer's own
  list goes by billing code and Amicus never claims to know it.
- **Referral** (CMS "Referral"): a written order from a primary care provider
  for specialist care. Amicus infers whether one is usually needed from
  `plan_type` (HMO and POS usually, PPO usually not, EPO sometimes).
- **Good Faith Estimate** (No Surprises Act, https://www.cms.gov/nosurprises):
  a provider's estimate for someone uninsured or self-paying; a bill $400 or more
  above it can be disputed.
