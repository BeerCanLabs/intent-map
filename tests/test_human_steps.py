"""Regression tests for optional demos[].human_steps (human gates & actions)."""
from __future__ import annotations

import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.classify import classify_action, demo_execution
from core.convert import load_map_file, normalize_epic_map
from core.validate import check_map, gate_action_warnings
from render.html import render_html
from render.layout import compute_epic_layout, human_step_tags
from render.svg import render_svg
from render.theme import resolve_theme

EXAMPLE = ROOT / "examples" / "webhook-delivery.json"

try:
    import jsonschema  # optional; schema checks run only when it is installed
except ImportError:  # pragma: no cover
    jsonschema = None


def base_map() -> dict:
    return copy.deepcopy(load_map_file(EXAMPLE))


def det_demo(doc: dict) -> dict:
    for d in doc["demos"]:
        if demo_execution(d["actions"])[0] == "DETERMINISTIC":
            return d
    raise AssertionError("example has no deterministic demo")


ALL_STEPS = [
    {"id": "h-approval", "kind": "approval", "when": "before",
     "summary": "Give explicit approval to move the service to the new owner",
     "reason": "The move is hard to reverse.", "owner": "Release approver"},
    {"id": "h-decision", "kind": "decision", "when": "before",
     "summary": "Agree the maintenance window with the support team"},
    {"id": "h-manual", "kind": "manual-action", "when": "if-needed",
     "summary": "Confirm the change in the admin console if an elevated confirmation is required",
     "reason": "The elevated confirmation is only available in the web console.", "owner": "Service admin"},
    {"id": "h-decision-2", "kind": "decision", "when": "if-needed",
     "summary": "Decide which identity signs the export if the scheduled identity is retired", "owner": "Finance lead"},
]


def with_steps(steps=None) -> dict:
    doc = base_map()
    det_demo(doc)["human_steps"] = copy.deepcopy(ALL_STEPS if steps is None else steps)
    return doc


class TestHumanStepsValidation(unittest.TestCase):
    def test_existing_maps_without_human_steps_stay_valid(self):
        res = check_map(base_map())
        self.assertTrue(res["ok"], res["errors"])

    def test_all_kinds_and_whens_with_and_without_optional_fields(self):
        res = check_map(with_steps())
        self.assertTrue(res["ok"], res["errors"])
        kinds = {(h["kind"], h["when"]) for h in ALL_STEPS}
        self.assertEqual({k for k, _ in kinds}, {"approval", "decision", "manual-action"})
        self.assertEqual({w for _, w in kinds}, {"before", "if-needed"})

    def test_empty_list_is_valid(self):
        self.assertTrue(check_map(with_steps([]))["ok"])

    def assertInvalid(self, doc, needle):
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any(needle in e for e in res["errors"]), res["errors"])

    def test_invalid_kind_rejected(self):
        steps = copy.deepcopy(ALL_STEPS[:1])
        steps[0]["kind"] = "review"
        self.assertInvalid(with_steps(steps), "kind must be")

    def test_invalid_when_rejected(self):
        steps = copy.deepcopy(ALL_STEPS[:1])
        steps[0]["when"] = "after"
        self.assertInvalid(with_steps(steps), "when must be")

    def test_extra_property_rejected(self):
        steps = copy.deepcopy(ALL_STEPS[:1])
        steps[0]["status"] = "done"
        self.assertInvalid(with_steps(steps), "unknown fields")

    def test_missing_required_field_rejected(self):
        for field in ("id", "kind", "when", "summary"):
            steps = copy.deepcopy(ALL_STEPS[:1])
            del steps[0][field]
            self.assertInvalid(with_steps(steps), f"missing '{field}'")

    def test_length_limits(self):
        steps = copy.deepcopy(ALL_STEPS[:1])
        steps[0]["summary"] = "short"
        self.assertInvalid(with_steps(steps), "summary must be")
        steps = copy.deepcopy(ALL_STEPS[:1])
        steps[0]["owner"] = "x" * 81
        self.assertInvalid(with_steps(steps), "owner must be")
        steps = copy.deepcopy(ALL_STEPS[:1])
        steps[0]["reason"] = "no"
        self.assertInvalid(with_steps(steps), "reason must be")

    def test_duplicate_id_in_demo_rejected(self):
        steps = copy.deepcopy(ALL_STEPS[:2])
        steps[1]["id"] = steps[0]["id"]
        self.assertInvalid(with_steps(steps), "used twice")

    def test_same_id_on_different_demos_allowed(self):
        doc = base_map()
        for d in doc["demos"][:2]:
            d["human_steps"] = copy.deepcopy(ALL_STEPS[:1])
        self.assertTrue(check_map(doc)["ok"])

    def test_non_list_rejected(self):
        doc = base_map()
        det_demo(doc)["human_steps"] = {"id": "h1"}
        self.assertInvalid(doc, "must be a list")

    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_json_schema(self):
        schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        jsonschema.validate(base_map(), schema)
        jsonschema.validate(with_steps(), schema)
        demo_schema = schema["properties"]["demos"]["items"]
        self.assertFalse(demo_schema["additionalProperties"])
        self.assertFalse(demo_schema["properties"]["human_steps"]["items"]["additionalProperties"])
        for mutate in (
            lambda s: s.update(kind="review"),
            lambda s: s.update(when="after"),
            lambda s: s.update(extra=1),
            lambda s: s.pop("summary"),
        ):
            steps = copy.deepcopy(ALL_STEPS[:1])
            mutate(steps[0])
            with self.assertRaises(jsonschema.ValidationError):
                jsonschema.validate(with_steps(steps), schema)


class TestHumanStepsDoNotClassify(unittest.TestCase):
    def test_deterministic_demo_stays_deterministic(self):
        doc = with_steps()
        d = det_demo(doc)
        self.assertEqual(demo_execution(d["actions"])[0], "DETERMINISTIC")
        view = check_map(doc)["view"]
        vd = next(x for x in view["demos"] if x["id"] == d["id"])
        self.assertEqual(vd["execution"], "DETERMINISTIC")
        self.assertEqual(vd["human_steps"], ALL_STEPS)

    def test_human_steps_preserved_by_normalize_and_render(self):
        doc = with_steps()
        norm, tpl = normalize_epic_map(doc)
        self.assertEqual(tpl, "epic-map-v3")
        self.assertEqual(det_demo(norm)["human_steps"], ALL_STEPS)
        html = render_html(doc)
        m = re.search(r'<script type="application/json" id="map-data">(.*?)<\/script>', html, re.S)
        embedded = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertEqual(det_demo(embedded)["human_steps"], ALL_STEPS)
        self.assertTrue(check_map(embedded)["ok"])


class TestGateWarnings(unittest.TestCase):
    def demo_with_action(self, summary, **labels):
        doc = base_map()
        d = det_demo(doc)
        a = d["actions"][0]
        a["summary"] = summary
        a.update(labels)
        # Keep the declared label consistent with the classifier so only warnings are under test.
        a["execution"] = classify_action(a)[0]
        return doc, d

    def gate_warnings(self, doc):
        return [w for w in check_map(doc)["warnings"] if "human_steps[]" in w]

    def test_warns_on_pre_work_approval_and_decision_phrasing(self):
        for summary in (
            "Get the release approver's explicit approval to transfer the service",
            "Obtain approval from the release manager before the cutover",
            "Agree the short merge freeze window with the fleet before starting",
            "Ask the owner to decide which board identity to use",
        ):
            doc, d = self.demo_with_action(summary)
            res = check_map(doc)
            warns = [w for w in res["warnings"] if "human_steps[]" in w]
            self.assertEqual(len(warns), 1, (summary, res["warnings"]))
            self.assertIn(f"demo {d['demo']} action", warns[0])

    def test_warning_does_not_make_map_invalid(self):
        doc, _ = self.demo_with_action("Obtain approval from the release manager before the cutover")
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])

    def test_no_false_positive_on_verification_phrasing(self):
        for summary in (
            "Approve the rendered layout",
            "Confirm the badge looks right",
            "Open the merchant portal in a browser and confirm recent receipts render correctly",
            "Assert the approval status field equals approved",
            "Get the response and assert approval status is approved",
            "Check the approver list is unchanged",
            "Assert settings, access lists and record counts are unchanged after the transfer",
        ):
            doc, d = self.demo_with_action(summary)
            self.assertEqual(gate_action_warnings(d), [], summary)
            self.assertEqual(self.gate_warnings(doc), [], summary)

    def test_examples_have_no_gate_warnings(self):
        self.assertEqual(self.gate_warnings(base_map()), [])


class TestHumanStepsRendering(unittest.TestCase):
    def test_card_tags(self):
        self.assertEqual(human_step_tags({"human_steps": ALL_STEPS}),
                         [("approval", "APPROVAL"), ("decision", "2 DECISIONS"), ("manual-action", "MANUAL")])
        self.assertEqual(human_step_tags({}), [])

    def test_renderer_emits_markers_tray_and_table(self):
        doc = with_steps()
        d = det_demo(doc)
        html = render_html(check_map(doc)["view"])
        svg = render_svg(check_map(doc)["view"])
        for out in (html, svg):
            self.assertIn('class="human-steps-tags"', out)
            self.assertIn(">APPROVAL</text>", out)
            self.assertIn(">2 DECISIONS</text>", out)
            self.assertIn(">MANUAL</text>", out)
            self.assertIn("Human gates and actions: 1 approval, 2 decisions, 1 manual action.", out)
            self.assertIn("Human Gates &amp; Actions", out)
        self.assertIn('class="contract-section human-steps-section"', html)
        self.assertIn(f'data-demo-id="{d["id"]}"', html)
        self.assertIn("Verification actions", html)
        self.assertIn("Human gates &amp; actions", html)
        self.assertIn("If needed", html)
        self.assertIn("Service admin", html)
        self.assertIn('class="human-steps-svg"', svg)
        # table comes after Shared Contract in the HTML
        self.assertLess(html.index('id="shared-contract-title"'), html.index('id="human-steps-title"'))

    def test_renderer_omits_everything_when_absent(self):
        doc = base_map()
        html = render_html(doc)
        svg = render_svg(doc)
        for out in (html, svg):
            self.assertNotIn("human-steps-tags", out)
            self.assertNotIn("Human Gates", out)
            self.assertNotIn("human-steps-svg", out)
        self.assertNotIn('class="contract-section human-steps-section"', html)

    def test_cards_without_steps_keep_their_height_and_cards_with_steps_grow(self):
        theme = resolve_theme("default")["theme"]
        def by_id(layout):
            return {c["demo"]["id"]: c for c in layout["cards"]}
        plain = by_id(compute_epic_layout(base_map(), theme))
        stepped_doc = with_steps()
        stepped = by_id(compute_epic_layout(stepped_doc, theme))
        sid = det_demo(stepped_doc)["id"]
        for cid, card in plain.items():
            if cid != sid:
                self.assertEqual(card["h"], stepped[cid]["h"], cid)
                self.assertEqual(card.get("human_rows") or [], [])
        self.assertGreater(stepped[sid]["h"], plain[sid]["h"])
        self.assertEqual(len(stepped[sid]["human_rows"]), 1)


if __name__ == "__main__":
    unittest.main()
