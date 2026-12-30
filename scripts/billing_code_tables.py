#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# ///
"""Build the public billing-code tables that explain codes on bills and EOBs.

    uv run scripts/billing_code_tables.py

Writes, from CMS downloads pinned by checksum so the output can be checked:

- src/amicus/services/hcpcs_2027.json: every HCPCS Level II code and HCPCS
  Level II modifier in the January 2027 alpha-numeric file, with its long
  description reassembled from its continuation records. CMS maintains Level II
  as a US Government work; dental (D) codes are CDT, licensed by the ADA, and
  are not in the public file.
- src/amicus/services/icd10cm_2027.tsv.gz: every billable ICD-10-CM code and its
  description from the FY2027 code file (encounters from October 1, 2026),
  published by CMS and CDC's National Center for Health Statistics; public
  domain.

CPT (HCPCS Level I) descriptors are copyrighted by the AMA, and UB-04 revenue
code descriptions by the AHA's NUBC, so neither is downloaded or committed:
billing_codes.py explains those codes by range in Amicus's own words.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "src/amicus/services"

HCPCS_URL = "https://www.cms.gov/files/zip/january-2027-alpha-numeric-hcpcs-file.zip"
HCPCS_SHA256 = "3431c598c98c8a0821c15e1eb558f4db5dc6adbb9a4382e7a5d1e389bf2106dd"
HCPCS_MEMBER = "HCPC2027_JAN_ANWEB.txt"
HCPCS_SOURCE = "CMS HCPCS Level II, January 2027 alpha-numeric file"

ICD_URL = "https://www.cms.gov/files/zip/2027-code-descriptions-tabular-order.zip"
ICD_SHA256 = "91c6c9d1117764ce72375a0f3a5493b1725dafbc1ab283b55799076c9e194965"
ICD_MEMBER = "Code Descriptions/icd10cm_codes_2027.txt"


def fetch(url: str, sha256: str) -> zipfile.ZipFile:
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        raise SystemExit(f"{url}: checksum {digest} does not match the pinned one")
    return zipfile.ZipFile(io.BytesIO(data))


def hcpcs(archive: zipfile.ZipFile) -> dict:
    """Codes and modifiers, each with its long description in one string.

    Record layout (HCPC2027_recordlayout.txt): code 1-5 (a modifier sits in
    4-5), record ID 11 (3 a code, 4 its continuation, 7 a modifier, 8 its
    continuation), long description 12-91.
    """
    codes: dict[str, str] = {}
    modifiers: dict[str, str] = {}
    text = archive.read(HCPCS_MEMBER).decode("latin-1")
    for row in text.splitlines():
        if len(row) < 12:
            continue
        kind, part = row[10], row[11:91].strip()
        table, key = (modifiers, row[3:5]) if kind in "78" else (codes, row[0:5])
        if kind in "37":
            table[key] = part
        elif kind in "48" and key in table:
            table[key] = f"{table[key]} {part}"
    return {
        "source": HCPCS_SOURCE,
        "url": HCPCS_URL,
        "codes": dict(sorted(codes.items())),
        "modifiers": dict(sorted(modifiers.items())),
    }


def icd10cm(archive: zipfile.ZipFile) -> bytes:
    """One "code<TAB>description" line per billable code, code without its dot."""
    rows = []
    for line in archive.read(ICD_MEMBER).decode("latin-1").splitlines():
        code, _, description = line.partition(" ")
        if code:
            rows.append(f"{code}\t{description.strip()}")
    return gzip.compress(("\n".join(rows) + "\n").encode(), mtime=0)


def main() -> None:
    table = hcpcs(fetch(HCPCS_URL, HCPCS_SHA256))
    (OUT / "hcpcs_2027.json").write_text(json.dumps(table, indent=0) + "\n")
    (OUT / "icd10cm_2027.tsv.gz").write_bytes(icd10cm(fetch(ICD_URL, ICD_SHA256)))
    print(f"{len(table['codes'])} HCPCS codes, {len(table['modifiers'])} modifiers")


if __name__ == "__main__":
    main()
