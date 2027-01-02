"""Tests for the User-facing / System demo classification and legacy compatibility."""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.classify import (
    NO_PAUSE_NOTE, SYSTEM_DEFINITION, USER_FACING_DEFINITION, classify_action, demo_execution,
    normalize_execution, user_sees_of,
)
from core.convert import load_map_file, normalize_epic_map, v1_to_v3, v2_to_v3
from core.derive import derive_epic_schedule
from core.validate import check_map
from render.html import render_html
from render.svg import render_svg
from render.theme import BUILTIN_THEMES, check_theme, contrast_ratio, load_theme, resolve_theme

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None

EXAMPLE = ROOT / "examples" / "webhook-delivery.json"
LEGACY = ROOT / "tests" / "fixtures" / "legacy-classification.json"
LEGACY_THEME = ROOT / "tests" / "fixtures" / "legacy-theme.json"


def _cli(*args):
    return subprocess.run([sys.executable, str(ROOT / "cli" / "map.py"), *map(str, args)],
                          capture_output=True, text=True, cwd=ROOT)


def _doc(path=EXAMPLE):
    return copy.deepcopy(load_map_file(path))


def _derived(html):
    m = re.search(r'<script type="application/json" id="map-derived">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


class TestNewClassification(unittest.TestCase):
    def test_explicit_flag_decides(self):
        self.assertEqual(classify_action({"user_facing": True, "summary": "Assert the new field is on the form"})[0], "USER_FACING")
        self.assertEqual(classify_action({"user_facing": False, "summary": "Run a SQL query to confirm the schema change"})[0], "SYSTEM")

    def test_driver_and_intervention_do_not_override(self):
        harness = {"driver": "harness-driven", "surfaces": ["api"], "intervention": "none",
                   "user_facing": True, "summary": "Assert the new form field exists"}
        self.assertEqual(classify_action(harness)[0], "USER_FACING")
        person = {"driver": "human-driven", "surfaces": ["ui"], "intervention": "person", "human_eyes": True,
                  "ambiguous": True, "user_facing": False, "summary": "A person runs a SQL query to check the schema"}
        self.assertEqual(classify_action(person)[0], "SYSTEM")

    def test_judgment_words_do_not_make_user_facing(self):
        for s in ("Review the stored records", "Decide the retry budget", "Save the approver identifier"):
            self.assertEqual(classify_action({"summary": s})[0], "SYSTEM", s)

    def test_inferred_experience_kinds(self):
        for s in ("A new field shows up on a form", "The customer receives a confirmation email",
                  "A notification is sent to the operator", "The audio prompt plays for callers"):
            self.assertEqual(classify_action({"summary": s})[0], "USER_FACING", s)
        for s in ("Run a SQL query to confirm a schema change occurred", "Inspect the worker logs for retries",
                  "The test suite passes with exit code 0"):
            self.assertEqual(classify_action({"summary": s})[0], "SYSTEM", s)

    def test_any_part_makes_demo_user_facing(self):
        acts = [{"user_facing": False, "summary": "Assert rows are stored"}, {"user_facing": True, "summary": "Receipt shown on the page"}]
        self.assertEqual(demo_execution(acts)[0], "USER_FACING")
        self.assertEqual(demo_execution(acts[:1])[0], "SYSTEM")

    def test_user_sees_falls_back_to_summary(self):
        acts = [{"user_facing": True, "user_sees": "The new field", "summary": "Assert the field exists"},
                {"user_facing": True, "summary": "Assert the banner shows"},
                {"user_facing": False, "summary": "Assert the row exists"}]
        self.assertEqual(user_sees_of(acts), ["The new field", "Assert the banner shows"])


class TestValidation(unittest.TestCase):
    def _with(self, **changes):
        doc = _doc()
        a = doc["demos"][0]["actions"][0]
        for k, v in changes.items():
            if v is None:
                a.pop(k, None)
            else:
                a[k] = v
        return check_map(doc)

    def test_examples_use_new_form(self):
        for p in (ROOT / "examples").glob("*.json"):
            doc = load_map_file(p)
            for d in doc.get("demos") or []:
                for a in d["actions"]:
                    self.assertIn("user_facing", a)
                    self.assertIn(a["execution"], ("USER_FACING", "SYSTEM"))

    def test_mismatch_rejected(self):
        res = self._with(execution="USER_FACING")
        self.assertFalse(res["ok"])
        self.assertTrue(any("is SYSTEM" in e for e in res["errors"]), res["errors"])

    def test_missing_user_facing_rejected(self):
        res = self._with(user_facing=None)
        self.assertFalse(res["ok"])
        self.assertTrue(any("needs user_facing" in e for e in res["errors"]), res["errors"])

    def test_non_bool_rejected(self):
        self.assertFalse(self._with(user_facing="yes")["ok"])

    def test_user_sees_on_system_rejected(self):
        self.assertFalse(self._with(user_sees="Something visible")["ok"])

    def test_legacy_alias_accepted(self):
        self.assertTrue(self._with(execution="DETERMINISTIC")["ok"])
        self.assertEqual(normalize_execution("INTERACTIVE"), "USER_FACING")

    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_schema(self):
        schema = json.loads((ROOT / "schemas" / "epic-map-v4.schema.json").read_text())
        schema_v3 = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        v = jsonschema.Draft202012Validator(schema)
        v.validate(_doc())
        jsonschema.Draft202012Validator(schema_v3).validate(_doc(LEGACY))
        bad = _doc()
        del bad["demos"][0]["actions"][0]["user_facing"]
        self.assertTrue(list(v.iter_errors(bad)))


class TestLegacyMaps(unittest.TestCase):
    def test_legacy_validates_and_maps_labels(self):
        doc = _doc(LEGACY)
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        for raw, view in zip(doc["demos"], res["view"]["demos"]):
            want = "USER_FACING" if any(a["execution"] == "INTERACTIVE" for a in raw["actions"]) else "SYSTEM"
            self.assertEqual(view["execution"], want)

    def test_legacy_optional_fields(self):
        doc = _doc(LEGACY)
        a = doc["demos"][0]["actions"][0]
        a.update(human_eyes=True, ambiguous=True, execution="INTERACTIVE")
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["view"]["demos"][0]["execution"], "USER_FACING")

    def test_legacy_mismatch_still_rejected(self):
        doc = _doc(LEGACY)
        doc["demos"][0]["actions"][0]["execution"] = "INTERACTIVE"
        self.assertFalse(check_map(doc)["ok"])

    def test_legacy_convert_and_derive(self):
        doc = _doc(LEGACY)
        norm, _ = normalize_epic_map(doc)
        self.assertEqual(norm, doc)
        self.assertTrue(check_map(derive_epic_schedule(norm))["ok"])
        r = _cli("derive", LEGACY)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = _cli("convert", LEGACY)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_v2_without_execution(self):
        v2 = _doc(LEGACY)
        v2["template"] = "epic-map-v2"
        want = {d["id"]: demo_execution(d["actions"])[0] for d in v2["demos"]}
        for d in v2["demos"]:
            for a in d["actions"]:
                del a["execution"]
        v3 = v2_to_v3(v2)
        self.assertTrue(check_map(v3)["ok"], check_map(v3)["errors"])
        self.assertEqual({d["id"]: demo_execution(d["actions"])[0] for d in v3["demos"]}, want)

    def test_v1_renders_new_label(self):
        v1 = {"kind": "epic-map", "template": "epic-map-v1", "version": 1,
              "epic": {"id": "sample", "title": "Sample epic"}, "stories": ["#1"],
              "slices": [{"id": "s1", "demo": 1, "name": "Show the page", "phase": 1,
                          "demo_line": "Show the new page working.", "stories": ["#1"]}],
              "phases": [{"phase": 1, "working": "The page is shown working."}]}
        res = check_map(v1_to_v3(v1))
        self.assertTrue(res["ok"], res["errors"])
        self.assertIn(">User-facing<", render_svg(res["view"]))

    def test_legacy_renders_new_labels(self):
        view = check_map(_doc(LEGACY))["view"]
        svg = render_svg(view)
        self.assertIn(">User-facing<", svg)
        self.assertIn(">System<", svg)
        self.assertNotIn("INTERACTIVE", svg)
        self.assertNotIn("DETERMINISTIC", svg)
        derived = _derived(render_html(view))
        self.assertEqual(derived["d3"]["execution"], "USER_FACING")
        self.assertEqual(derived["d1"]["action_kinds"], ["SYSTEM", "SYSTEM"])
        self.assertTrue(derived["d3"]["user_sees"])

    def test_legacy_theme(self):
        legacy = json.loads(LEGACY_THEME.read_text())
        self.assertTrue(check_theme(legacy)["ok"])
        res = resolve_theme(str(LEGACY_THEME))
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["theme"]["colors"]["badges"]["USER_FACING"], legacy["colors"]["badges"]["INTERACTIVE"])
        override = {"colors": {"badges": {"DETERMINISTIC": {"ink": "#000000"}}}}
        self.assertEqual(resolve_theme(override)["theme"]["colors"]["badges"]["SYSTEM"]["ink"], "#000000")
        render_html(check_map(_doc(LEGACY))["view"], theme=str(LEGACY_THEME))
        if jsonschema is not None:
            schema = json.loads((ROOT / "schemas" / "map-theme-v1.schema.json").read_text())
            jsonschema.validate(legacy, schema)
            for t in BUILTIN_THEMES:
                jsonschema.validate(load_theme(t), schema)


class TestRendering(unittest.TestCase):
    def test_key_on_map_in_all_themes(self):
        view = check_map(_doc())["view"]
        for t in BUILTIN_THEMES:
            svg = render_svg(view, theme=t)
            html = render_html(view, theme=t)
            for out in (svg, html):
                self.assertIn('class="kind-legend"', out)
                self.assertIn('data-icon="eye"', out)
                self.assertIn('data-icon="gear"', out)
                self.assertNotIn('data-icon="check-box"', out)
                for text in (USER_FACING_DEFINITION, SYSTEM_DEFINITION, NO_PAUSE_NOTE):
                    self.assertIn(text, out)
            self.assertLess(svg.index('class="kind-legend"'), svg.index("INTENT"))
            c = load_theme(t)["colors"]
            self.assertGreaterEqual(contrast_ratio(c["textMuted"], c["surface"]), 4.5, t)

    def test_no_pills_hides_key(self):
        self.assertNotIn("kind-legend", render_svg(check_map(_doc())["view"], show_pills=False))

    def test_initiative_has_no_key(self):
        doc = load_map_file(ROOT / "examples" / "platform-modernization.json")
        self.assertNotIn("kind-legend", render_svg(check_map(doc)["view"]))

    def test_tray_wording(self):
        html = render_html(check_map(_doc())["view"])
        self.assertIn("What a person can see:", html)
        self.assertIn("does not make work wait", html)
        for old in ("needs you", "You will", "Execution Classification", "INTERACTIVE"):
            self.assertNotIn(old, html)
        self.assertEqual(_derived(html)["d3"]["user_sees"][0], "The Delivery Log page with filters for endpoint and status")

    def test_user_sees_is_escaped(self):
        doc = _doc()
        d3 = next(d for d in doc["demos"] if d["id"] == "d3")
        d3["actions"][0]["user_sees"] = "</script><b>x</b>"
        html = render_html(check_map(doc)["view"])
        self.assertNotIn("</script><b>x</b>", html)


class TestSignOff(unittest.TestCase):
    def test_sign_off_after_completion(self):
        doc = _doc()
        doc["approval"]["state"] = "approved"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.json"
            p.write_text(json.dumps(doc))
            r = _cli("complete", p, "--demo", "d3")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = _cli("complete", p, "--demo", "d3", "--signed-off-by", "Maya Chen", "--at", "2026-12-28")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Recorded sign-off", r.stdout)
            r = _cli("complete", p, "--demo", "d3")
            self.assertEqual(r.returncode, 0, r.stderr)
            d3 = next(d for d in json.loads(p.read_text())["demos"] if d["id"] == "d3")
            self.assertTrue(d3["completed"])
            self.assertEqual(d3["sign_off"], {"by": "Maya Chen", "at": "2026-12-28"})


if __name__ == "__main__":
    unittest.main()
