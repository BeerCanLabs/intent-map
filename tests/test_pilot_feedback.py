"""Tests for the pilot-feedback fixes: story coverage, classification labels and cues,
safe epic_map links, and the license file."""
from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.classify import action_warnings, classify_action
from core.convert import load_map_file
from core.validate import check_epic_map, check_initiative_map, is_safe_link
from render.html import render_html

HARNESS_API = {"driver": "harness-driven", "surfaces": ["api"], "intervention": "none"}
UNSAFE = ["javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "//evil.example",
          "vbscript:msgbox(1)", "http://example.com/map.html", "file:///etc/passwd",
          "java\tscript:alert(1)", " JaVaScRiPt:alert(1)"]
SAFE = ["https://example.com/map.html", "./epic-1.html", "maps/epic-1.html", "../epic-1.html"]


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "cli" / "map.py"), *args],
                          capture_output=True, text=True, cwd=ROOT)


class TestStoryCoverageV3(unittest.TestCase):
    def _doc(self):
        return copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))

    def test_uncovered_story_in_v3_is_an_error(self):
        doc = self._doc()
        doc["stories"] = ["PROJ-1", "PROJ-2", "PROJ-3"]
        doc["demos"][0]["stories"] = ["PROJ-1"]
        doc["demos"][1]["stories"] = ["PROJ-2"]
        res = check_epic_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("story PROJ-3 is not in any demo" in e for e in res["errors"]), res["errors"])

    def test_fully_covered_stories_in_v3_pass(self):
        doc = self._doc()
        doc["stories"] = ["PROJ-1", "PROJ-2"]
        doc["demos"][0]["stories"] = ["PROJ-1"]
        doc["demos"][1]["stories"] = ["PROJ-2"]
        res = check_epic_map(doc)
        self.assertTrue(res["ok"], res["errors"])

    def test_v3_without_stories_list_is_unaffected(self):
        res = check_epic_map(self._doc())
        self.assertTrue(res["ok"], res["errors"])


class TestClassifyCliRequiresLabels(unittest.TestCase):
    def test_summary_without_labels_fails(self):
        r = _cli("classify", "--summary", "Check the page looks right to the approver")
        self.assertEqual(r.returncode, 2)
        for flag in ("--driver", "--surfaces", "--intervention"):
            self.assertIn(flag, r.stderr)

    def test_summary_missing_one_label_fails(self):
        r = _cli("classify", "--summary", "POST a form payload and assert 201",
                 "--driver", "harness-driven", "--surfaces", "api")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--intervention", r.stderr)

    def test_file_mode_needs_no_labels(self):
        r = _cli("classify", "--file", "examples/webhook-delivery.json")
        self.assertEqual(r.returncode, 0, r.stderr)


class TestJudgmentAndKeywordCues(unittest.TestCase):
    def test_judgment_phrase_is_not_deterministic(self):
        action = dict(HARNESS_API, summary="Check the page looks right to the approver")
        cls, rules = classify_action(action)
        self.assertEqual(cls, "INTERACTIVE")
        self.assertTrue(rules)
        r = _cli("classify", "--summary", action["summary"], "--driver", "harness-driven",
                 "--surfaces", "api", "--intervention", "none")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("INTERACTIVE"), r.stdout)

    def test_review_and_decide_are_judgment(self):
        for summary in ("Review the migration report for anomalies", "Decide whether the rollout continues"):
            cls, _ = classify_action(dict(HARNESS_API, summary=summary))
            self.assertEqual(cls, "INTERACTIVE", summary)

    def test_lookup_is_not_a_judgment_cue(self):
        cls, rules = classify_action(dict(HARNESS_API, summary="Lookup the order record by id and assert HTTP 200"))
        self.assertEqual(cls, "DETERMINISTIC", rules)

    def test_form_payload_warns_instead_of_forcing_interactive(self):
        action = dict(HARNESS_API, summary="POST a form payload and assert 201")
        cls, rules = classify_action(action)
        self.assertEqual(cls, "DETERMINISTIC", rules)
        warns = action_warnings(action)
        self.assertEqual(len(warns), 1)
        self.assertIn("'form'", warns[0])
        r = _cli("classify", "--summary", action["summary"], "--driver", "harness-driven",
                 "--surfaces", "api", "--intervention", "none", "--json")
        out = json.loads(r.stdout)
        self.assertEqual(out["execution"], "DETERMINISTIC")
        self.assertTrue(out["warnings"])

    def test_form_with_ui_labels_stays_interactive(self):
        cls, _ = classify_action({"driver": "human-driven", "surfaces": ["ui"], "intervention": "person",
                                  "summary": "Fill in the sign-up form and submit it"})
        self.assertEqual(cls, "INTERACTIVE")

    def test_validator_reports_form_warning_without_failing(self):
        doc = copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))
        target = next(d for d in doc["demos"] if d["actions"][0]["execution"] == "DETERMINISTIC")
        target["actions"][0]["summary"] = "POST a form payload and assert 201"
        res = check_epic_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("'form'" in w for w in res["warnings"]), res["warnings"])

    def test_strong_ui_cues_still_force_interactive(self):
        for summary in ("Verify rendered status badge shows green on screen",
                        "Check the browser console for warning messages"):
            cls, _ = classify_action(dict(HARNESS_API, summary=summary))
            self.assertEqual(cls, "INTERACTIVE", summary)


class TestSafeEpicMapLinks(unittest.TestCase):
    def _init(self, link):
        doc = copy.deepcopy(load_map_file(ROOT / "examples" / "platform-modernization.json"))
        doc["epics"][0]["epic_map"] = link
        return doc

    def test_helper(self):
        for link in UNSAFE:
            self.assertFalse(is_safe_link(link), link)
        for link in SAFE:
            self.assertTrue(is_safe_link(link), link)

    def test_validator_rejects_unsafe_links(self):
        for link in UNSAFE:
            res = check_initiative_map(self._init(link))
            self.assertFalse(res["ok"], link)
            self.assertTrue(any("not a safe link" in e for e in res["errors"]), (link, res["errors"]))

    def test_validator_allows_https_and_relative_links(self):
        for link in SAFE:
            res = check_initiative_map(self._init(link))
            self.assertTrue(res["ok"], (link, res["errors"]))

    @unittest.skipUnless(shutil.which("node"), "node not available")
    def test_renderer_links_only_safe_urls(self):
        html = render_html(load_map_file(ROOT / "examples" / "platform-modernization.json"), theme="default")
        m = re.search(r"function safeHref\(value\) \{[\s\S]*?\n  \}\n", html)
        self.assertIsNotNone(m, "safeHref helper missing from rendered HTML")
        script = m.group(0) + "\nconst cases = " + json.dumps(UNSAFE + SAFE) + ";\n" + \
            "console.log(JSON.stringify(cases.map(safeHref)));"
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        results = json.loads(out.stdout)
        self.assertEqual(results, [False] * len(UNSAFE) + [True] * len(SAFE))
        # Both link forms in the detail panel go through safeHref.
        self.assertIn("safeHref(epic.epic_map)", html)
        self.assertIn("safeHref(epic.epic_map.url)", html)
        self.assertNotIn('<a href="' + "' + esc(epic.epic_map)", html)


class TestLicense(unittest.TestCase):
    def test_apache_license_present(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("Apache License", text)
        self.assertIn("Version 2.0, January 2004", text)
        self.assertIn("Copyright 2026 BeerCanLabs", text)


if __name__ == "__main__":
    unittest.main()
