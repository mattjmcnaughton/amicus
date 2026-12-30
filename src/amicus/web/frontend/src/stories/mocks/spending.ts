// The Spending screen's summary for the synthetic Example Household, as the API
// returns it for the seed. National figures are the published MEPS 2023 percentiles.
import type { SpendingSummary } from "../../features/spending/types";

export const householdSpending: SpendingSummary = {
  year: 2026,
  years: [2026],
  months_elapsed: 12,
  people: [
    {
      name: "Jordan",
      out_of_pocket: [0, 0, 0, 0, 9500, 0, 27200, 0, 21230, 25500, 0, 0],
      total: [0, 0, 0, 0, 9500, 0, 49800, 0, 21230, 42000, 0, 0],
      out_of_pocket_rank: 74,
      total_rank: 44,
    },
    {
      name: "Casey",
      out_of_pocket: [0, 0, 0, 0, 0, 8000, 0, 0, 18000, 0, 18600, 0],
      total: [0, 0, 0, 0, 0, 21000, 0, 0, 18000, 0, 72600, 0],
      out_of_pocket_rank: 63,
      total_rank: 43,
    },
    {
      name: "Robin",
      out_of_pocket: [0, 0, 0, 0, 0, 0, 0, 2420, 0, 7500, 10500, 0],
      total: [0, 0, 0, 0, 0, 0, 0, 6120, 0, 36000, 22700, 0],
      out_of_pocket_rank: 51,
      total_rank: 34,
    },
  ],
  family: {
    name: "Everyone",
    out_of_pocket: [0, 0, 0, 0, 9500, 8000, 27200, 2420, 39230, 33000, 29100, 0],
    total: [0, 0, 0, 0, 9500, 21000, 49800, 6120, 39230, 78000, 95300, 0],
    out_of_pocket_rank: 58,
    total_rank: 25,
  },
  person_benchmark: {
    label: "people",
    out_of_pocket: {
      mean: 100068,
      share_zero: 0.274,
      percentiles: {
        "10": 0,
        "20": 0,
        "25": 0,
        "30": 1000,
        "40": 6600,
        "50": 17400,
        "60": 34200,
        "70": 63100,
        "75": 83800,
        "80": 117800,
        "90": 244300,
        "95": 423700,
        "99": 1240000,
      },
    },
    total: {
      mean: 748726,
      share_zero: 0.144,
      percentiles: {
        "10": 0,
        "20": 14200,
        "25": 27000,
        "30": 43400,
        "40": 87400,
        "50": 158300,
        "60": 267200,
        "70": 445800,
        "75": 596800,
        "80": 812100,
        "90": 1833000,
        "95": 3415000,
        "99": 9344300,
      },
    },
  },
  family_benchmark: {
    label: "families of 3",
    out_of_pocket: {
      mean: 263316,
      share_zero: 0.068,
      percentiles: {
        "10": 1600,
        "20": 12600,
        "25": 19800,
        "30": 29600,
        "40": 60800,
        "50": 99700,
        "60": 157200,
        "70": 246700,
        "75": 316200,
        "80": 411800,
        "90": 647100,
        "95": 1203100,
        "99": 2307200,
      },
    },
    total: {
      mean: 2228310,
      share_zero: 0.022,
      percentiles: {
        "10": 74000,
        "20": 211200,
        "25": 288700,
        "30": 369500,
        "40": 608800,
        "50": 867800,
        "60": 1360300,
        "70": 2020100,
        "75": 2448700,
        "80": 3192000,
        "90": 5573600,
        "95": 9061000,
        "99": 18666700,
      },
    },
  },
  waiting_for_eob: 1,
  source: "AHRQ Medical Expenditure Panel Survey, 2023 Full Year File (HC-251)",
  source_url:
    "https://meps.ahrq.gov/mepsweb/data_stats/download_data_files_detail.jsp?cboPufNumber=HC-251",
  source_year: 2023,
};

const nothing = Array(12).fill(0);

/** Jordan's own Entity: one person and nothing spent yet this year. */
export const emptySpending: SpendingSummary = {
  ...householdSpending,
  people: [
    {
      name: "Jordan",
      out_of_pocket: nothing,
      total: nothing,
      out_of_pocket_rank: null,
      total_rank: null,
    },
  ],
  family: null,
  family_benchmark: null,
  waiting_for_eob: 0,
};

/** Partway through the year: averages count only the months that have started. */
export const midYearSpending: SpendingSummary = { ...householdSpending, months_elapsed: 9 };
