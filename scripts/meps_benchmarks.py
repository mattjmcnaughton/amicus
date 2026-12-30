#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["pandas>=2.2"]
# ///
"""Compute the national spending benchmarks in src/amicus/services/meps_2023.json.

    uv run scripts/meps_benchmarks.py

Reads AHRQ's Medical Expenditure Panel Survey 2023 Full Year Consolidated file
(HC-251), a public-domain survey of the US civilian noninstitutionalized
population, and writes survey-weighted percentiles of each person's yearly
healthcare spending (TOTEXP23: payments from every source) and out-of-pocket
spending (TOTSLF23: paid by the person or their family), for everyone, by age
band, and for families by size. Premiums are not included in either.

The download is pinned by checksum so the output can be reproduced and checked.
Statistical Brief #560 and the Peterson-KFF Health System Tracker publish
matching cut-points from the same survey.
"""

from __future__ import annotations

import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

URL = "https://meps.ahrq.gov/data_files/pufs/h251/h251dta.zip"
SHA256 = "82e321f4b372043154355de3257758a89728873b171ef2d12f5efff01fb7c0b1"
OUT = Path(__file__).resolve().parent.parent / "src/amicus/services/meps_2023.json"

SOURCE = "AHRQ Medical Expenditure Panel Survey, 2023 Full Year File (HC-251)"
PAGE = (
    "https://meps.ahrq.gov/mepsweb/data_stats/download_data_files_detail.jsp"
    "?cboPufNumber=HC-251"
)
NOTE = (
    "Survey-weighted, US civilian noninstitutionalized population. "
    "2023 dollars, in cents. Premiums excluded."
)

PERCENTILES = [10, 20, 25, 30, 40, 50, 60, 70, 75, 80, 90, 95, 99]
AGE_BANDS = [("0-17", 0, 17), ("18-44", 18, 44), ("45-64", 45, 64), ("65+", 65, 200)]
FAMILY_SIZES = [("1", 1, 1), ("2", 2, 2), ("3", 3, 3), ("4+", 4, 99)]


def weighted_percentiles(values: pd.Series, weights: pd.Series) -> dict[str, int]:
    """The smallest value at or above each weighted share of people, in cents."""
    order = values.argsort(kind="stable")
    v = values.to_numpy()[order]
    cum = weights.to_numpy()[order].cumsum()
    total = cum[-1]
    out = {}
    for p in PERCENTILES:
        i = int((cum >= total * p / 100).argmax())
        out[str(p)] = round(float(v[i]) * 100)
    return out


def summary(values: pd.Series, weights: pd.Series) -> dict:
    return {
        "mean": round(float((values * weights).sum() / weights.sum()) * 100),
        "share_zero": round(float(weights[values <= 0].sum() / weights.sum()), 3),
        "percentiles": weighted_percentiles(values, weights),
        "sample": len(values),
    }


def both(frame: pd.DataFrame, weight: str) -> dict:
    return {
        "total": summary(frame["TOTEXP23"], frame[weight]),
        "out_of_pocket": summary(frame["TOTSLF23"], frame[weight]),
    }


def main() -> None:
    raw = urllib.request.urlopen(URL, timeout=120).read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SHA256:
        raise SystemExit(f"Checksum mismatch for {URL}: {digest}")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".dta"))
        cols = ["DUID", "FAMIDYR", "FAMSZEYR", "AGELAST", "TOTEXP23", "TOTSLF23"]
        cols += ["PERWT23F", "FAMWT23F"]
        frame = pd.read_stata(
            io.BytesIO(z.read(name)), columns=cols, convert_categoricals=False
        )

    # People in scope for the year have a positive person weight.
    people = frame[frame["PERWT23F"] > 0]
    by_age = {
        label: both(
            people[(people["AGELAST"] >= lo) & (people["AGELAST"] <= hi)], "PERWT23F"
        )
        for label, lo, hi in AGE_BANDS
    }

    # A family is everyone sharing a dwelling unit and yearly family ID; its
    # weight sits on each member's record.
    members = frame[
        (frame["FAMWT23F"] > 0) & (frame["FAMIDYR"].astype(str).str.strip() != "")
    ]
    families = members.groupby(["DUID", "FAMIDYR"]).agg(
        TOTEXP23=("TOTEXP23", "sum"),
        TOTSLF23=("TOTSLF23", "sum"),
        FAMWT23F=("FAMWT23F", "first"),
        size=("FAMSZEYR", "first"),
    )
    by_size = {
        label: both(
            families[(families["size"] >= lo) & (families["size"] <= hi)], "FAMWT23F"
        )
        for label, lo, hi in FAMILY_SIZES
    }

    OUT.write_text(
        json.dumps(
            {
                "source": SOURCE,
                "url": PAGE,
                "year": 2023,
                "note": NOTE,
                "person": {"all": both(people, "PERWT23F"), "by_age": by_age},
                "family": {
                    "all": both(families, "FAMWT23F"),
                    "by_size": by_size,
                },
            },
            indent=2,
        )
        + "\n"
    )
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
