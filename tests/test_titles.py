"""Tests for Intent Map v0.11.0: epic and initiative title convention."""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from core.validate import check_map

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> dict:
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


class TitleConventionTests(unittest.TestCase):
    def check(self, title: str, mode: str = "marked") -> tuple[dict, list[str], list[str]]:
        if mode == "initiative":
            d = _load("platform-modernization.json")
            key = "initiative"
        else:
            d = _load("complete-handoff.json")
            key = "epic"
            if mode == "unmarked":
                d.pop("handoff")
        d[key]["title"] = title
        res = check_map(copy.deepcopy(d))
        prefix = key + ".title "
        errors = [e for e in res["errors"] if e.startswith(prefix)]
        warnings = [w for w in res["warnings"] if w.startswith(prefix)]
        return res, errors, warnings

    def assert_objective(self, title: str, fragment: str):
        with self.subTest(title=title, mode="marked"):
            res, errors, _ = self.check(title, "marked")
            self.assertFalse(res["ok"])
            self.assertTrue(any(fragment in e for e in errors), (errors, res["warnings"]))
        for mode in ("unmarked", "initiative"):
            with self.subTest(title=title, mode=mode):
                title_i = title
                res, errors, warnings = self.check(title_i, mode)
                self.assertTrue(res["ok"], res["errors"])
                self.assertEqual(errors, [])
                self.assertTrue(any(fragment in w for w in warnings), warnings)

    def assert_fuzzy(self, title: str, fragment: str, modes=("marked", "unmarked", "initiative")):
        for mode in modes:
            with self.subTest(title=title, mode=mode):
                res, errors, warnings = self.check(title, mode)
                self.assertTrue(res["ok"], res["errors"])
                self.assertEqual(errors, [])
                self.assertTrue(any(fragment in w for w in warnings), warnings)

    def assert_clean(self, title: str, mode: str = "marked"):
        with self.subTest(title=title, mode=mode):
            res, errors, warnings = self.check(title, mode)
            self.assertTrue(res["ok"], res["errors"])
            self.assertEqual(errors + warnings, [])

    def test_conforming_titles_are_clean(self):
        self.assert_clean("Notify members when library holds arrive")
        self.assert_clean("Connect customers to Google Drive")
        self.assert_clean("Enable SSO and API access")
        self.assert_clean("Improve checkout in New York")
        self.assert_clean("Support 2000 users simultaneously")
        self.assert_clean("Verify SHA-256 checksums for uploads")
        self.assert_clean("Enable 24/7 customer support")
        self.assert_clean("Self-serve service catalog", "initiative")
        self.assert_clean("Modern multi-region platform", "initiative")

    def test_character_limit(self):
        exact = "Deliver notifications to every registered reader"
        exact = exact + "s" * (50 - len(exact))
        self.assertEqual(len(exact), 50)
        self.assert_clean(exact)
        self.assert_objective(exact + "s", "51 characters")
        self.assert_clean("  " + exact + "  ")

    def test_word_limit(self):
        self.assert_clean("Let all members see their library holds")
        self.assert_objective("Let all our members see their library holds", "8 words")
        self.assert_clean("Open the self-serve book catalog")

    def test_short_titles_only_warn(self):
        self.assert_fuzzy("Refund orders", "has 2 words", ("marked", "unmarked"))
        self.assert_fuzzy("Marketplace", "has 1 word", ("initiative",))
        self.assert_clean("Self-serve library catalog", "initiative")

    def test_version_numbers(self):
        for suffix in ("v2", "V3", "2.0", "1.4.2", "version 3"):
            self.assert_objective("Sync library modules " + suffix, "version number")

    def test_tickets_and_ids(self):
        for suffix in ("#104", "PROJ-123", "issue 12", "gh-8", "epic 4",
                       "123e4567-e89b-12d3-a456-426614174000"):
            with self.subTest(suffix=suffix):
                # Keep each title within the character limit.
                title = "Sync books " + suffix
                res, errors, _ = self.check(title, "marked")
                self.assertFalse(res["ok"])
                self.assertTrue(any("ticket number or ID" in e for e in errors), errors)
                for mode in ("unmarked", "initiative"):
                    res, errors, warnings = self.check(title, mode)
                    self.assertTrue(res["ok"], res["errors"])
                    self.assertTrue(any("ticket number or ID" in w for w in warnings), warnings)

    def test_dates(self):
        for suffix in ("2026-12-30", "12/30/2026", "December", "Dec 4", "4 January",
                       "Q4", "FY27", "2027"):
            self.assert_objective("Sync library modules " + suffix, "date")

    def test_title_case_all_caps_and_lowercase_warn(self):
        self.assert_fuzzy("Notify Members About Library Holds", "Title Case", ("marked", "unmarked"))
        self.assert_fuzzy("Self-Serve Service Catalog", "Title Case", ("initiative",))
        self.assert_fuzzy("NOTIFY MEMBERS ABOUT HOLDS", "ALL CAPS")
        self.assert_fuzzy("notify members about holds", "lowercase letter")

    def test_epic_should_start_with_verb(self):
        self.assert_fuzzy("Library hold pickup notices", "should start with a verb", ("marked", "unmarked"))

    def test_initiative_should_be_noun_phrase(self):
        self.assert_fuzzy("Build service catalog", "should be a short noun phrase", ("initiative",))

    def test_list_like_titles_warn(self):
        for title in (
            "Sync and handover of service definitions",
            "Sync books and films and music",
            "Collect books, films, music",
            "Collect books, films and music",
            "Collect books; collect films",
        ):
            modes = ("marked", "unmarked") if title.startswith(("Sync", "Collect")) else ("initiative",)
            self.assert_fuzzy(title, "reads like a list", modes)
        self.assert_fuzzy("Library books, films, music", "reads like a list", ("initiative",))

    def test_proper_nouns_from_context(self):
        d = _load("complete-handoff.json")
        d["epic"]["title"] = "Connect Library Portal"
        d["defined_terms"] = [{"term": "Library Portal", "definition": "The main website members use to borrow books."}]
        res = check_map(d)
        self.assertEqual([w for w in res["warnings"] if w.startswith("epic.title")], [])

        d["defined_terms"] = []
        d["epic"]["outcome"] = "Library members use Library Portal to see when a reserved book is ready."
        res = check_map(d)
        self.assertEqual([w for w in res["warnings"] if w.startswith("epic.title")], [])

    def test_shipped_examples_follow_convention(self):
        for path in sorted((ROOT / "examples").glob("*.json")):
            with self.subTest(example=path.name):
                res = check_map(json.loads(path.read_text(encoding="utf-8")))
                self.assertTrue(res["ok"], res["errors"])
                found = [m for m in res["errors"] + res["warnings"]
                         if m.startswith(("epic.title", "initiative.title"))]
                self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
