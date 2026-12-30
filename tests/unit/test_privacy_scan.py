"""The privacy scan blocks real-looking personal data and lets synthetic data through.

Positive samples are assembled at runtime so this file holds no matchable value.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "privacy_scan", Path(__file__).resolve().parents[2] / "scripts" / "privacy_scan.py"
)
assert _spec is not None and _spec.loader is not None
scan = sys.modules["privacy_scan"] = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scan)


def rules(text: str, path: str = "notes.md") -> list[str]:
    return [f.rule for f in scan.scan_file(path, text.encode())]


class Blocks(unittest.TestCase):
    def test_personal_identifiers(self):
        cases = {
            "ssn: " + "123" + "-45-" + "6789": "SSN-like",
            "call (" + "617" + ") 555-" + "2368": "phone",
            "Provider NPI " + "1" + "234567893": "NPI",
            "EIN: " + "12" + "-3456789": "tax ID",
            "Member ID: " + "W" + "123456789": "member number",
            "claim #" + "A1B2C3D4": "claim number",
            "Group number: " + "0" + "1234567": "group number",
            "Group: " + "88" + "41203": "group number",
            "Plan ID: " + "12345" + "NY0010001": "plan number",
            "RxBIN " + "610" + "014": "rxbin number",
            "RxPCN: " + "MEDD" + "ADV1": "rxpcn number",
            "contact jane.doe@" + "gmail.com": "email",
        }
        for text, rule in cases.items():
            with self.subTest(rule=rule):
                found = rules(text)
                self.assertTrue(any(rule in r for r in found), found)

    def test_credentials(self):
        for text in (
            "OPENROUTER_API_KEY=" + "sk-or-v1-" + "a" * 40,
            "DATABASE_URL=postgresql://amicus_rw:"
            + "s3cretpass"
            + "@db.neon.example:5432/amicus",
        ):
            with self.subTest(text=text[:12]):
                self.assertIn("credential", rules(text))

    def test_files_that_hold_real_records(self):
        for path in (
            "exports/expenses.csv",
            "receipt.pdf",
            "docs/scan.jpg",
            "IMG_0001.heic",
            ".env",
            ".env.local",
        ):
            with self.subTest(path=path):
                self.assertTrue(rules("", path))


class Allows(unittest.TestCase):
    def test_synthetic_values(self):
        for text in (
            "jordan@example.test",
            "Call (617) 555-0142",
            "NPI 0000000001",
            "EIN 00-1234567",
            "Member ID: EX-48213",
            "Account #: SYN-000-1123",
            "Group number: EX-GRP-0042",
            "Group: Family coverage",
            "Plan: Example Choice PPO 2000",
            "Plan year 2026",
            "onReviewPlan?: (planId: string) => void;",
            "edit(planId: string, edit: PlanEdit): Promise<void>;",
            "Date of service 2026-11-24, paid $105.00",
            "postgresql://postgres:postgres@localhost:5433/amicus",
        ):
            with self.subTest(text=text):
                self.assertEqual(rules(text), [])

    def test_generated_samples_env_example_and_screenshots(self):
        for path in (
            "fixtures/synthetic/receipt-willowbrook.pdf",
            ".env.example",
            "docs/screenshots/log.png",
            "fixtures/synthetic/receipt-photo.jpg",
            "fixtures/synthetic/receipt-photo.heic",
        ):
            with self.subTest(path=path):
                self.assertEqual(scan.scan_path(path), [])

    def test_allow_marker(self):
        self.assertEqual(rules("ssn " + "123-45-6789  # privacy-scan: allow"), [])


if __name__ == "__main__":
    unittest.main()
