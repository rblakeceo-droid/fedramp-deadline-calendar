"""Tests for the FedRAMP deadline calendar.

These check the script against dates we already know from FedRAMP's own
sources, and check that it never outputs a date that isn't in the file.

Run:  python -m unittest -v
Needs fedramp-consolidated-rules.json in this folder
(run `python fedramp_calendar.py --download` once to get it).
"""

import json
import re
import tempfile
import unittest
from pathlib import Path

import fedramp_calendar as fc

RULES = Path(__file__).with_name(fc.DEFAULT_RULES_FILE)


@unittest.skipUnless(RULES.exists(), "rules file not downloaded yet")
class KnownDates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = RULES.read_text(encoding="utf-8")
        cls.rules = fc.load_rules(RULES)
        cls.entries = fc.extract_dates(cls.rules)

    def find(self, **match):
        return [e for e in self.entries
                if all(getattr(e, k) == v for k, v in match.items())]

    # --- Dates confirmed from FedRAMP Notice NTC-0014 and the rules file ---

    def test_vdr_ver_mandatory_dec_7_2026(self):
        for code in ("VDR", "VER"):
            for kind in ("obtain", "maintain"):
                with self.subTest(code=code, kind=kind):
                    self.assertTrue(self.find(ruleset=code, kind=kind,
                                              date="2026-12-07"))

    def test_vdr_ver_grace_ends_mar_7_2027(self):
        for code in ("VDR", "VER"):
            with self.subTest(code=code):
                self.assertTrue(self.find(ruleset=code, kind="grace",
                                          date="2027-03-07"))

    # --- Dates written in rule text (FRC-CSF-RDY, FedRAMP Ready conversion) ---

    def test_fedramp_ready_dates_from_rule_text(self):
        found = {e.date for e in self.find(rule_id="FRC-CSF-RDY")}
        self.assertIn("2026-11-17", found)
        self.assertIn("2027-12-31", found)

    # --- One example per type, so a parsing change can't silently drop one ---

    def test_security_inbox_effective_jan_5_2026(self):
        self.assertTrue(self.find(ruleset="AFC", kind="obtain", date="2026-01-05"))

    def test_rev5_cds_grace_feb_1_2028(self):
        self.assertTrue(self.find(ruleset="CDS", cert_type="Rev5", kind="grace",
                                  date="2028-02-01"))

    # --- Safety checks ---

    def test_never_invents_a_date(self):
        """Every date the script outputs must appear in FedRAMP's file."""
        for e in self.entries:
            with self.subTest(date=e.date, source=e.source_path):
                if e.kind == "rule_text":
                    y, m, d = e.date.split("-")
                    month = fc.dt.date(int(y), int(m), int(d)).strftime("%B")
                    pattern = rf"{month} {int(d)}, {y}"
                    self.assertRegex(self.raw, re.escape(pattern))
                else:
                    self.assertIn(f'"{e.date}"', self.raw)

    def test_every_entry_says_where_it_came_from(self):
        for e in self.entries:
            self.assertTrue(e.source_path)
            self.assertEqual(e.rules_version, self.rules["info"]["version"])

    def test_output_is_the_same_every_run(self):
        """Running twice on the same file must give identical output."""
        outputs = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                fc.main(["--rules", str(RULES), "--out", tmp,
                         "--today", "2026-11-02"])
                outputs.append({p.name: p.read_bytes()
                                for p in Path(tmp).iterdir()})
        self.assertEqual(outputs[0], outputs[1])


class Parsing(unittest.TestCase):
    """Small checks that don't need the real file."""

    def test_reads_a_date_written_in_words(self):
        self.assertEqual(fc.TEXT_DATE.findall("by November 17, 2026 at the latest"),
                         [("November", "17", "2026")])

    def test_rejects_a_file_that_isnt_the_rules_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp, "bad.json")
            bad.write_text(json.dumps({"hello": "world"}))
            with self.assertRaises(ValueError):
                fc.load_rules(bad)


if __name__ == "__main__":
    unittest.main()
