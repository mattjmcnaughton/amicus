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

## Expense

One medical expense (IRS 502), including self-paid ones. A **claim** (CMS) is
the request to the plan; Amicus keeps "claim" for a later record of that
request, its number and status.

| Field | Meaning | Source |
| --- | --- | --- |
| `date` (Date of service) | When the care was given | EOB |
| `patient` | Who received the care | EOB |
| `provider` | Who gave the care | CMS "Provider" |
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

## Where an expense stands

The server works out three statuses for every expense, plus one next step
(`services/lifecycle.py`). Without a recorded claim, the claim status is
inferred: an EOB or plan paid figure means processed, out-of-network care means
not submitted, and other covered care means submitted by the provider.

- **Claim:** the statuses above, or `no_claim` for self-pay and excluded care.
- **Payment:** patient responsibility (or the billed amount for self-pay)
  compared with amount paid, net of insurance reimbursements: wait for EOB,
  balance due, check before paying (in-network preventive care with a charge),
  paid, nothing owed, overpaid, or on hold while denied.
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
