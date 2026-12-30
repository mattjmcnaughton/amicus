// Spending by person and month, beside national benchmarks, as the API sends it. Integer cents.

export type Measure = "out_of_pocket" | "total";

/** One person's, or the family's, spending in each month of the year. */
export interface SpendingSeries {
  name: string;
  out_of_pocket: number[];
  total: number[];
  /** Roughly what share of people (or families this size) spent less in a year; null when nothing was spent. */
  out_of_pocket_rank: number | null;
  total_rank: number | null;
}

export interface Distribution {
  mean: number;
  share_zero: number;
  /** Percentile (10 to 99) to the yearly amount at it. */
  percentiles: Record<number, number>;
}

export interface Benchmark {
  /** Who the figures describe, such as "people" or "families of 3". */
  label: string;
  out_of_pocket: Distribution;
  total: Distribution;
}

export interface SpendingSummary {
  year: number;
  years: number[];
  /** Months of `year` that have started, so an average month leaves out the future. */
  months_elapsed: number;
  people: SpendingSeries[];
  /** Everyone together; null when the Entity has one person. */
  family: SpendingSeries | null;
  person_benchmark: Benchmark;
  family_benchmark: Benchmark | null;
  /** Covered expenses in the year still without a plan paid figure. */
  waiting_for_eob: number;
  source: string;
  source_url: string;
  source_year: number;
}
