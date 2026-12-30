// The preventive services most plans must cover in network at no cost (ACA
// §2713), as HealthCare.gov lists them from USPSTF, HRSA (women's guidelines and
// Bright Futures) and CDC vaccine schedules. Ages are inclusive, in whole years.
import data from "./services.json";

export type Group = keyof typeof data.sources;
export type Sex = "female" | "male";

export interface PreventiveService {
  id: string;
  name: string;
  group: Group;
  minAge?: number;
  maxAge?: number;
  sex?: Sex;
  frequency?: string;
  /** Only some people need it; the doctor decides who. */
  risk?: string;
  note?: string;
}

export const SOURCES: Record<Group, { label: string; url: string }> = data.sources;
export const SERVICES = data.services as PreventiveService[];

/** Who to match: an age and sex typed on the page, never stored. Either may be unknown. */
export interface Person {
  age?: number;
  sex?: Sex;
}

export interface Matches {
  /** Recommended for everyone like this person. */
  everyone: PreventiveService[];
  /** Recommended only at higher risk; the doctor decides. */
  ifAtRisk: PreventiveService[];
}

const fits = (s: PreventiveService, { age, sex }: Person) =>
  (sex === undefined || s.sex === undefined || s.sex === sex) &&
  (age === undefined || (age >= (s.minAge ?? 0) && age <= (s.maxAge ?? Number.POSITIVE_INFINITY)));

/** The services that fit a person; with an unknown age or sex, every one that could. */
export function servicesFor(person: Person): Matches {
  const fit = SERVICES.filter((s) => fits(s, person));
  return { everyone: fit.filter((s) => !s.risk), ifAtRisk: fit.filter((s) => s.risk) };
}

/** "Ages 45 to 75", "Ages 65 and up", or "" when the source gives no range. */
export function ageRange({ minAge, maxAge }: PreventiveService): string {
  if (minAge === undefined && maxAge === undefined) return "";
  if (maxAge === 0) return "Newborns";
  if (maxAge === undefined) return `Ages ${minAge} and up`;
  if (!minAge) return `Up to age ${maxAge}`;
  return `Ages ${minAge} to ${maxAge}`;
}
