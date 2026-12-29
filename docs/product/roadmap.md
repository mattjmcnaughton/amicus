# Roadmap

Planned features that are not built yet. The app shows them as "soon" items.
Terms follow [docs/glossary.md](../glossary.md). Examples are synthetic.

## Preventive care

**Preventive care** (CMS: "Preventive Care", "preventive services") is routine
care to prevent illness or catch it early, such as screenings, check-ups,
immunizations and counseling. Support could mean:

- **Tag expenses as preventive.** Under the ACA, in-network preventive services
  that a plan must cover usually cost the patient $0: no copayment, coinsurance
  or deductible. A preventive expense with a patient responsibility above $0
  is worth flagging, because it is often a coding or billing error to dispute.
  Example: Casey's annual check-up at Willowbrook Family Medicine shows a $45.00
  patient responsibility on the EOB, and Amicus flags it.
- **Remind when preventive services are due**, by age, sex or schedule, from the
  covered members and the dates of past preventive expenses. Example: Jordan's
  last routine dental cleaning was more than six months ago.
- **Apply the HDHP preventive care safe harbor** (IRS 969). An HDHP may pay for
  preventive care before the deductible is met without losing HSA eligibility.
  Deductible progress should leave these expenses out, and the cost Q&A should
  say that a preventive visit costs nothing even when the deductible is unmet.

## Other planned features

- Denials and appeals: draft an appeal for a denied claim.
- Find care and Prices: web search for providers and prices (Slice 3).
- Export for HSA: a record of HSA distributions and their receipts.
- Forward documents by email to an Amicus address.
