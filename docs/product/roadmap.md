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

## Ways to save

The Spending screen shows these as "coming soon" under More ways to save.
Negotiation scripts (Lower a bill) are built.

- **Prescription prices.** For a prescription in the Log, compare what the
  plan charged with Cost Plus Drugs, whose price API is public and needs no
  key, and link to GoodRx for coupon prices. GoodRx's own API needs an approved
  partnership, pre-approved designs and no stored prices, so Amicus links out
  instead. A drug name is health detail: look it up only when the User asks.
  Example: Casey's generic refill at Cedar Hollow Pharmacy cost $38.00 through
  the plan; Amicus shows the same drug's listed cash price beside it.
- **HSA: reimburse now or later.** For a qualified medical expense paid out of
  pocket, show the choice between an HSA distribution now and leaving the money
  invested to reimburse later (IRS 969 sets no deadline, as long as the expense
  came after the HSA was opened and the receipt is kept). Needs the HSA's
  opening date and an assumed return the User sets.

## Other planned features

- Denials and appeals: draft an appeal for a denied claim.
- Find care and Prices: web search for providers and prices (Slice 3).
- Export for HSA: a record of HSA distributions and their receipts.
- Forward documents by email to an Amicus address.
