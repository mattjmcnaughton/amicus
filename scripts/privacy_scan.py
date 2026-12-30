#!/usr/bin/env python3
"""Block personal health and financial data from entering this public repository.

A backstop for obvious mistakes, run with gitleaks in pre-commit and CI (see
AGENTS.md). It cannot tell a real amount or provider from an invented one, so
reviewing the provenance of every example is still required.

Usage:
    scripts/privacy_scan.py            # every tracked file
    scripts/privacy_scan.py --staged   # staged content (pre-commit)
    scripts/privacy_scan.py PATH...    # these files

Exit status is 1 when anything is found. Findings print the file, line and rule,
never the matched value.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import PurePosixPath

ALLOW_MARKER = "privacy-scan: allow"

SYNTHETIC_DIR = "fixtures/synthetic/"
# Exports, dumps, captures, recordings and documents.
FORBIDDEN_SUFFIXES = {
    ".csv", ".tsv", ".ofx", ".qfx", ".qif", ".xls", ".xlsx", ".ods",
    ".sql", ".dump", ".db", ".sqlite", ".sqlite3", ".har",
    ".mp4", ".mov", ".webm", ".gif", ".doc", ".docx", ".eml", ".msg",
}  # fmt: skip
# PDFs and phone photos only as generated synthetic samples.
DOCUMENT_SUFFIXES = {".pdf", ".heic"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
# Synthetic captures, and generated sample screenshots and photos
# (scripts/generate_synthetic_images.py, checked by its drift test).
IMAGE_DIRS = ("docs/screenshots/", "src/amicus/web/frontend/public/", SYNTHETIC_DIR)
FORBIDDEN_NAMES = re.compile(r"(^|/)\.env(\.(?!example$)[^/]*)?$")

# Project metadata may name the author; that is not user data.
AUTHOR_METADATA = {"pyproject.toml", ".copier-answers.yml", "LICENSE"}
# The lockfiles carry package metadata only.
SKIP_TEXT = {"uv.lock", "pnpm-lock.yaml", "package-lock.json"}

EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b"
)
SYNTHETIC_EMAIL_DOMAIN = re.compile(
    r"(^|\.)example\.(test|com|org|net)$|(^|\.)test$|(^|\.)invalid$"
)
# Package scopes and similar look like emails but are not.
NOT_EMAIL_DOMAINS = re.compile(r"\.(png|jpg|svg|js|ts|tsx|css)$")

SSN = re.compile(r"(?<![\d-])(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?![\d-])")
# US phone numbers, except the fictional 555-0100 to 555-0199 range.
PHONE = re.compile(
    r"(?<![\d.])(?:\+?1[-. ]?)?\(?([2-9]\d{2})\)?[-. ](\d{3})[-. ](\d{4})(?![\d.])"
)
# Real NPIs start with 1 or 2; synthetic ones use leading zeros.
NPI = re.compile(r"(?i)\bNPI\b\W{0,4}([12]\d{9})\b")
# Real EINs never start with 00.
EIN = re.compile(r"(?i)\b(?:EIN|TIN|tax\s*id)\b\W{0,4}((?!00)\d{2}-?\d{7})\b")
# Member, subscriber, policy, group, claim and account numbers must look synthetic.
ID_FIELD = re.compile(
    r"(?i)\b(member|subscriber|policy|group|plan|contract|hios|claim|account"
    r"|medical record|mrn)"
    # Values need a digit: real IDs have one, and code such as `planId: string`
    # does not.
    r"\s*(?:id|no\.?|number|#)\s*[:#]?\s*((?=[A-Za-z0-9-]*\d)[A-Za-z0-9][A-Za-z0-9-]{5,})"
)
# Plan and pharmacy identifiers written without "number" or "ID", such as a
# group or RxBIN value after a colon. Only values with a digit count, so prose
# like "Group: Family" passes.
PLAN_FIELD = re.compile(
    r"(?i)\b(group|plan|rx\s*(?:grp|group|bin|pcn))\s*[:#]?\s*"
    r"((?=[A-Za-z0-9-]*\d)[A-Za-z0-9][A-Za-z0-9-]{5,})\b"
)
SYNTHETIC_ID = re.compile(r"(?i)^(EX|SYN|TEST|FAKE)[-_]?|0000|^X+$")
CREDENTIAL = re.compile(
    r"sk-(?:or-v1-|ant-|proj-)?[A-Za-z0-9_-]{20,}"  # OpenRouter, Anthropic, OpenAI
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}"
    r"|postgres(?:ql)?(?:\+\w+)?://[^:\s/]+:(?!postgres@|password@|amicus@)[^@\s]+@(?!localhost|127\.0\.0\.1|postgres[:/])"
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where}: {self.rule}"


def scan_path(path: str) -> list[Finding]:
    """Rules that depend only on the file's path."""
    p = PurePosixPath(path)
    suffix = p.suffix.lower()
    if FORBIDDEN_NAMES.search(path):
        return [Finding(path, 0, "environment file (secrets belong outside Git)")]
    if suffix in FORBIDDEN_SUFFIXES:
        return [
            Finding(path, 0, f"{suffix} files may hold exports, dumps or recordings")
        ]
    if suffix in DOCUMENT_SUFFIXES and not path.startswith(SYNTHETIC_DIR):
        return [
            Finding(path, 0, f"documents belong only in {SYNTHETIC_DIR}, generated")
        ]
    if suffix in IMAGE_SUFFIXES and not path.startswith(IMAGE_DIRS):
        return [
            Finding(
                path,
                0,
                "images belong only in docs/screenshots/ (synthetic captures)"
                f" or {SYNTHETIC_DIR} (generated)",
            )
        ]
    return []


def scan_text(path: str, text: str) -> list[Finding]:
    """Rules applied to each line of a text file."""
    name = PurePosixPath(path).name
    if name in SKIP_TEXT:
        return []
    findings = []
    for number, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARKER in line:
            continue

        def add(rule: str, number: int = number) -> None:
            findings.append(Finding(path, number, rule))

        if CREDENTIAL.search(line):
            add("credential")
        if name not in AUTHOR_METADATA:
            for m in EMAIL.finditer(line):
                domain = m.group(1).lower()
                if not SYNTHETIC_EMAIL_DOMAIN.search(
                    domain
                ) and not NOT_EMAIL_DOMAINS.search(domain):
                    add("email outside example.test")
                    break
        if SSN.search(line):
            add("SSN-like number")
        for m in PHONE.finditer(line):
            if not (m.group(2) == "555" and m.group(3).startswith("01")):
                add("phone number (use 555-01xx)")
                break
        if NPI.search(line):
            add("NPI (synthetic NPIs start with 0)")
        if EIN.search(line):
            add("tax ID (synthetic tax IDs start with 00)")
        for m in (*ID_FIELD.finditer(line), *PLAN_FIELD.finditer(line)):
            if not SYNTHETIC_ID.search(m.group(2)):
                kind = re.sub(r"\s+", "", m.group(1).lower())
                add(f"{kind} number (synthetic IDs start with EX- or SYN-)")
                break
    return findings


def scan_file(path: str, data: bytes) -> list[Finding]:
    findings = scan_path(path)
    if findings or b"\0" in data[:8192]:
        return findings
    return scan_text(path, data.decode("utf-8", errors="replace"))


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def staged() -> list[tuple[str, bytes]]:
    paths = (
        git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
        .decode()
        .split("\0")
    )
    return [(p, git("show", f":{p}")) for p in paths if p]


def tracked() -> list[tuple[str, bytes]]:
    out = []
    for p in git("ls-files", "-z").decode().split("\0"):
        if not p:
            continue
        try:
            with open(p, "rb") as f:
                out.append((p, f.read()))
        except (IsADirectoryError, FileNotFoundError):
            continue  # submodules and symlinks to directories, or deleted files
    return out


def main(argv: list[str]) -> int:
    if argv == ["--staged"]:
        files = staged()
    elif argv:
        files = []
        for p in argv:
            with open(p, "rb") as f:
                files.append((p, f.read()))
    else:
        files = tracked()
    findings = [f for path, data in files for f in scan_file(path, data)]
    for f in findings:
        print(f, file=sys.stderr)
    if findings:
        print(
            f"\nprivacy_scan: {len(findings)} finding(s). Only synthetic data may"
            " be committed; see AGENTS.md. Replace each value with an obviously"
            " fictional one.",
            file=sys.stderr,
        )
        return 1
    print(f"privacy_scan: {len(files)} file(s) clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
