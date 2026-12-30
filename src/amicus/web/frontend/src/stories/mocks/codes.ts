// The codes on the synthetic service lines, explained as the API explains them.
// Generated from services/billing_codes.py over invented lines; codes are public
// code-set numbers, and CPT ones carry Amicus's own range summaries, not AMA text.
import type { CodeExplanation, ServiceLine } from "../../features/domain";

type Codes = Pick<
  ServiceLine,
  "modifiers" | "revenueCode" | "diagnosisCodes" | "placeOfService" | "flags"
> & {
  explanations: CodeExplanation[];
};

export const CODES: Partial<Record<string, Codes>> = {
  "99213": {
    modifiers: [],
    revenueCode: "",
    diagnosisCodes: ["L82.1"],
    placeOfService: "11",
    explanations: [
      {
        code: "99213",
        kind: "cpt",
        title: "Office or outpatient visit, established patient",
        detail:
          "The bill describes it as “Office visit, established patient”. Level 3 of 5. A higher level means the notes should show more complex decision making or more time, and it costs more.",
        implication: "",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "CPT",
      },
      {
        code: "L82.1",
        kind: "icd10cm",
        title: "Other seborrheic keratosis",
        detail: "Diagnosis in the skin conditions chapter.",
        implication: "",
        source: "CMS and CDC ICD-10-CM, FY2027",
        label: "ICD-10-CM",
      },
      {
        code: "11",
        kind: "pos",
        title: "Office",
        detail: "Where the service was given.",
        implication: "",
        source: "CMS Place of Service Code Set",
        label: "Place of service",
      },
    ],
    flags: [],
  },
  "97110": {
    modifiers: [],
    revenueCode: "",
    diagnosisCodes: [],
    placeOfService: "11",
    explanations: [
      {
        code: "97110",
        kind: "cpt",
        title: "Physical or occupational therapy",
        detail: "The bill describes it as “Therapeutic exercise”.",
        implication: "",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "CPT",
      },
      {
        code: "11",
        kind: "pos",
        title: "Office",
        detail: "Where the service was given.",
        implication: "",
        source: "CMS Place of Service Code Set",
        label: "Place of service",
      },
    ],
    flags: [],
  },
  "97140": {
    modifiers: [],
    revenueCode: "",
    diagnosisCodes: [],
    placeOfService: "11",
    explanations: [
      {
        code: "97140",
        kind: "cpt",
        title: "Physical or occupational therapy",
        detail: "The bill describes it as “Manual therapy”.",
        implication: "",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "CPT",
      },
      {
        code: "11",
        kind: "pos",
        title: "Office",
        detail: "Where the service was given.",
        implication: "",
        source: "CMS Place of Service Code Set",
        label: "Place of service",
      },
    ],
    flags: [],
  },
  "80053": {
    modifiers: [],
    revenueCode: "",
    diagnosisCodes: ["R53.83"],
    placeOfService: "81",
    explanations: [
      {
        code: "80053",
        kind: "cpt",
        title: "Lab test panel (several tests run together)",
        detail: "The bill describes it as “Comprehensive metabolic panel”.",
        implication: "",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "CPT",
      },
      {
        code: "R53.83",
        kind: "icd10cm",
        title: "Other fatigue",
        detail: "Diagnosis in the symptoms and abnormal findings chapter.",
        implication: "",
        source: "CMS and CDC ICD-10-CM, FY2027",
        label: "ICD-10-CM",
      },
      {
        code: "81",
        kind: "pos",
        title: "Independent laboratory",
        detail: "Where the service was given.",
        implication: "",
        source: "CMS Place of Service Code Set",
        label: "Place of service",
      },
    ],
    flags: [],
  },
  "99396": {
    modifiers: [],
    revenueCode: "",
    diagnosisCodes: ["Z00.00"],
    placeOfService: "11",
    explanations: [
      {
        code: "99396",
        kind: "cpt",
        title: "Preventive visit (annual physical), established patient",
        detail:
          "The bill describes it as “Preventive visit, est. patient”. A routine checkup with no specific problem. Most plans must cover it in network with no copay or deductible under the Affordable Care Act.",
        implication:
          "If you were charged for this line, ask the plan why a preventive visit had cost sharing.",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "CPT",
      },
      {
        code: "Z00.00",
        kind: "icd10cm",
        title: "Encounter for general adult medical examination without abnormal findings",
        detail: "Diagnosis in the checkups, screenings and other reasons for a visit chapter.",
        implication:
          "This diagnosis says the visit was a routine checkup or screening. Preventive care is covered in network with no cost sharing; if you were charged, ask whether the visit was billed as diagnostic by mistake.",
        source: "CMS and CDC ICD-10-CM, FY2027",
        label: "ICD-10-CM",
      },
      {
        code: "11",
        kind: "pos",
        title: "Office",
        detail: "Where the service was given.",
        implication: "",
        source: "CMS Place of Service Code Set",
        label: "Place of service",
      },
    ],
    flags: [],
  },
  "99214": {
    modifiers: ["25"],
    revenueCode: "",
    diagnosisCodes: ["R10.9"],
    placeOfService: "11",
    explanations: [
      {
        code: "99214",
        kind: "cpt",
        title: "Office or outpatient visit, established patient",
        detail:
          "The bill describes it as “Office visit, est. patient”. Level 4 of 5. A higher level means the notes should show more complex decision making or more time, and it costs more.",
        implication:
          "This is one of the highest levels. If the visit was short or simple, ask the billing office which level of decision making or how much time the notes document. Billing a higher level than the notes support is called upcoding.",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "CPT",
      },
      {
        code: "25",
        kind: "modifier",
        title: "A separate visit on the same day as another service",
        detail: "",
        implication:
          "Two visits are billed for one appointment. That is allowed when a separate problem needed its own work, such as at a checkup or alongside a procedure, and the extra visit usually costs you. Ask what separate problem was treated.",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "Modifier",
      },
      {
        code: "R10.9",
        kind: "icd10cm",
        title: "Unspecified abdominal pain",
        detail: "Diagnosis in the symptoms and abnormal findings chapter.",
        implication: "",
        source: "CMS and CDC ICD-10-CM, FY2027",
        label: "ICD-10-CM",
      },
      {
        code: "11",
        kind: "pos",
        title: "Office",
        detail: "Where the service was given.",
        implication: "",
        source: "CMS Place of Service Code Set",
        label: "Place of service",
      },
    ],
    flags: [],
  },
  "36415": {
    modifiers: [],
    revenueCode: "",
    diagnosisCodes: ["Z00.00"],
    placeOfService: "11",
    explanations: [
      {
        code: "36415",
        kind: "cpt",
        title: "Blood draw or IV started by a clinician",
        detail: "The bill describes it as “Blood draw”.",
        implication: "",
        source: "Amicus's summary by code range; CPT descriptions are copyrighted by the AMA",
        label: "CPT",
      },
      {
        code: "Z00.00",
        kind: "icd10cm",
        title: "Encounter for general adult medical examination without abnormal findings",
        detail: "Diagnosis in the checkups, screenings and other reasons for a visit chapter.",
        implication:
          "This diagnosis says the visit was a routine checkup or screening. Preventive care is covered in network with no cost sharing; if you were charged, ask whether the visit was billed as diagnostic by mistake.",
        source: "CMS and CDC ICD-10-CM, FY2027",
        label: "ICD-10-CM",
      },
      {
        code: "11",
        kind: "pos",
        title: "Office",
        detail: "Where the service was given.",
        implication: "",
        source: "CMS Place of Service Code Set",
        label: "Place of service",
      },
    ],
    flags: [],
  },
} as Partial<Record<string, Codes>>;

/** What the checkup visit's codes say together. */
export const CHECKUP_FLAGS: string[] = [
  "A preventive visit and a problem visit were billed together. The problem visit can have a copay or deductible even when the checkup is free. Ask what separate problem was treated.",
];
