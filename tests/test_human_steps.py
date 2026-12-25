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
from render.layout import compute_epic_layout, human_step_counts, stop_gate_label, stoppage_summary_text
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


THEME = resolve_theme("default")["theme"]


def layout_of(doc: dict) -> dict:
    return compute_epic_layout(check_map(doc)["view"], THEME)


def cards_by_id(layout: dict) -> dict:
    return {c["demo"]["id"]: c for c in layout["cards"]}


def set_steps(doc: dict, demo_id: str, steps: list[dict]) -> None:
    next(d for d in doc["demos"] if d["id"] == demo_id)["human_steps"] = copy.deepcopy(steps)


def step(sid: str, kind: str, when: str) -> dict:
    return {"id": sid, "kind": kind, "when": when, "summary": f"Human step {sid} for the {kind} case"}


def fixture_map() -> dict:
    """Webhook example with: Phase 1 start gate (d2), sequential entry gate plus if-needed (d4),
    if-needed only (d5), and a merge target with a before gate plus if-needed (d6)."""
    doc = base_map()
    set_steps(doc, "d2", [step("h2", "decision", "before")])
    set_steps(doc, "d4", [step("h4a", "approval", "before"), step("h4b", "manual-action", "if-needed")])
    set_steps(doc, "d5", [step("h5", "manual-action", "if-needed")])
    set_steps(doc, "d6", [step("h6a", "approval", "before"), step("h6b", "decision", "if-needed")])
    return doc


def lane_of(layout: dict, card: dict) -> dict:
    return next(l for l in layout["lanes"] if l["lane"]["id"] == card["demo"]["lane_id"])


def rects_overlap(a, b, pad: float = 0.0) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw + pad and bx < ax + aw + pad and ay < by + bh + pad and by < ay + ah + pad


class TestHumanStepsRendering(unittest.TestCase):
    def test_gate_labels(self):
        self.assertEqual(stop_gate_label([step("a", "approval", "before")]), "APPROVAL")
        self.assertEqual(stop_gate_label([step("a", "manual-action", "before")]), "MANUAL")
        self.assertEqual(stop_gate_label([step("a", "decision", "before"), step("b", "approval", "before")]), "2 STOPS")

    def test_no_footer_badges_inside_cards_and_card_sizes_unchanged(self):
        doc = fixture_map()
        for out in (render_html(doc), render_svg(doc)):
            self.assertNotIn("human-steps-tags", out)
            self.assertNotIn("human-tag", out)
        plain = cards_by_id(layout_of(base_map()))
        stepped = cards_by_id(layout_of(doc))
        for cid, card in plain.items():
            self.assertEqual(card["h"], stepped[cid]["h"], cid)
            self.assertEqual(card["w"], stepped[cid]["w"], cid)
            self.assertNotIn("human_rows", stepped[cid])

    def test_stop_gate_placements(self):
        layout = layout_of(fixture_map())
        gates = {g["target"]: g for g in layout["stop_gates"]}
        self.assertEqual(set(gates), {"d2", "d4", "d6"})
        self.assertEqual(gates["d2"]["placement"], "start")
        self.assertEqual(gates["d4"]["placement"], "entry")
        self.assertEqual(gates["d6"]["placement"], "merge")
        cards = cards_by_id(layout)
        for g in gates.values():
            # gate sits just left of its card, leaving room for the short arrow into the card
            self.assertLess(g["x"] + g["w"], cards[g["target"]]["x"])
            expected = 24.0 if g["placement"] == "merge" else 16.0
            self.assertAlmostEqual(cards[g["target"]]["x"] - (g["x"] + g["w"]), expected, delta=0.2)
        # a merge gate ends before its lane's left border
        mg = gates["d6"]
        lane = lane_of(layout, cards["d6"])
        self.assertLessEqual(mg["x"] + mg["w"], lane["x"] - 4)
        # merge gate sits between the join dot and the card
        join = next(j for j in layout["join_nodes"] if j["target"] == "d6")
        self.assertLess(join["x"] + join["r"], gates["d6"]["x"])
        svg = render_svg(fixture_map())
        self.assertEqual(svg.count('class="stop-gate human-marker"'), 3)
        self.assertIn("stop-gate-stub", svg)

    def test_incoming_edges_stop_at_gates(self):
        layout = layout_of(fixture_map())
        cuts = layout["edge_cuts"]
        gates = {g["target"]: g for g in layout["stop_gates"]}
        cut_targets = set()
        for ep in layout["edges"]:
            if ep["index"] in cuts:
                cut_targets.add(ep["to"])
                end_x = float(cuts[ep["index"]]["d"].split(" L ")[-1].split()[0])
                self.assertAlmostEqual(end_x, gates[ep["to"]]["x"], delta=0.15)
        self.assertEqual(cut_targets, {"d4", "d6"})

    def test_if_needed_markers_are_outside_below_cards(self):
        layout = layout_of(fixture_map())
        markers = {m["target"]: m for m in layout["if_needed_markers"]}
        self.assertEqual(set(markers), {"d4", "d5", "d6"})
        cards = cards_by_id(layout)
        for cid, m in markers.items():
            c = cards[cid]
            self.assertGreater(m["y"], c["y"] + c["h"])
            self.assertGreaterEqual(m["x"], c["x"])
            self.assertLessEqual(m["x"] + m["w"], c["x"] + c["w"])
            # stays inside its lane band
            lane = lane_of(layout, c)
            self.assertLessEqual(m["y"] + m["h"], lane["y"] + lane["h"])
        self.assertEqual(markers["d4"]["label"], "if needed \u00b7 manual")
        # if-needed steps never cut an arrow
        self.assertNotIn("d5", {ep["to"] for ep in layout["edges"] if ep["index"] in layout["edge_cuts"]})

    def test_markers_do_not_overlap_cards(self):
        for doc in (fixture_map(),):
            layout = layout_of(doc)
            boxes = [(c["x"], c["y"], c["w"], c["h"]) for c in layout["cards"]]
            for g in layout["stop_gates"]:
                for b in boxes:
                    self.assertFalse(rects_overlap((g["x"], g["y"], g["w"], g["h"]), b), g["target"])
            for m in layout["if_needed_markers"]:
                for b in boxes:
                    self.assertFalse(rects_overlap((m["x"], m["y"], m["w"], m["h"]), b), m["target"])

    def test_stacked_parallel_phase_with_gates(self):
        doc = base_map()
        # d2 and d3 are both Phase 1 starts in different slices; stack a second Phase 1 demo is not
        # possible without schema changes, so stack in Phase 2: d4 (slice-2) gets a sibling.
        d4 = next(d for d in doc["demos"] if d["id"] == "d4")
        sib = copy.deepcopy(d4)
        sib["id"] = "d4b"
        sib["name"] = "Replay a second batch"
        sib["actions"] = [dict(a, id=a["id"] + "b") for a in sib["actions"]]
        doc["demos"].append(sib)
        # renumber demos in phase order
        order = sorted(doc["demos"], key=lambda d: (d["phase"], d["demo"], d["id"]))
        for n, d in enumerate(order, start=1):
            d["demo"] = n
        doc["demos"] = order
        doc["edges"].append({"from": "d2", "to": "d4b", "label": "Dead-letter entries", "intent": "Replay reads the dead-letter records."})
        set_steps(doc, "d4", [step("s1", "approval", "before"), step("s2", "manual-action", "if-needed")])
        set_steps(doc, "d4b", [step("s3", "decision", "before"), step("s4", "decision", "before"), step("s5", "manual-action", "if-needed")])
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        layout = layout_of(doc)
        cards = cards_by_id(layout)
        self.assertEqual(cards["d4"]["x"], cards["d4b"]["x"])
        gates = {g["target"]: g for g in layout["stop_gates"]}
        self.assertEqual(gates["d4b"]["label"], "2 STOPS")
        markers = {m["target"]: m for m in layout["if_needed_markers"]}
        upper, lower = sorted((cards["d4"], cards["d4b"]), key=lambda c: c["y"])
        upper_id = upper["demo"]["id"]
        m = markers[upper_id]
        # the upper card's if-needed marker fits in the gap above the lower stacked card
        self.assertGreaterEqual(m["y"], upper["y"] + upper["h"])
        self.assertLessEqual(m["y"] + m["h"], lower["y"])
        boxes = [(c["x"], c["y"], c["w"], c["h"]) for c in layout["cards"]]
        for item in list(gates.values()) + list(markers.values()):
            for b in boxes:
                self.assertFalse(rects_overlap((item["x"], item["y"], item["w"], item["h"]), b), item["target"])
        lane = next(l for l in layout["lanes"] if l["lane"]["id"] == "slice-2")
        lm = markers[lower["demo"]["id"]]
        self.assertLessEqual(lm["y"] + lm["h"], lane["y"] + lane["h"])

    def test_header_stoppage_count_and_pluralization(self):
        self.assertEqual(stoppage_summary_text(3, 4), "3 hard stops \u00b7 4 if needed")
        self.assertEqual(stoppage_summary_text(1, 0), "1 hard stop")
        self.assertEqual(stoppage_summary_text(0, 1), "1 if needed")
        self.assertEqual(stoppage_summary_text(0, 0), "")
        doc = fixture_map()
        self.assertEqual(human_step_counts(doc), (3, 3))
        html = render_html(doc)
        self.assertIn('class="stoppage-summary"', html)
        self.assertIn("3 hard stops \u00b7 3 if needed", html)
        self.assertIn('href="#human-gates"', html)
        self.assertIn('id="human-gates"', html)
        one = base_map()
        set_steps(one, "d1", [step("o1", "approval", "before")])
        self.assertIn("1 hard stop</text>", render_svg(one))

    def test_tray_and_table_distinguish_hard_stops(self):
        html = render_html(fixture_map())
        self.assertIn("Hard stop \u00b7 Before", html)
        self.assertIn("hs-hard", html)
        self.assertIn("hs-cond", html)
        self.assertIn("Verification actions", html)
        self.assertIn("Human gates &amp; actions", html)
        svg = render_svg(fixture_map())
        self.assertIn("hs-when-hard", svg)
        self.assertIn("hs-when-cond", svg)
        self.assertLess(html.index('id="shared-contract-title"'), html.index('id="human-gates"'))

    def test_renderer_omits_everything_when_absent(self):
        doc = base_map()
        html = render_html(doc)
        svg = render_svg(doc)
        for out in (html, svg):
            for needle in ('class="stop-gate', 'class="if-needed-marker', 'class="stoppage-summary', "Human Gates", 'class="human-steps-svg', 'data-stoppage'):
                self.assertNotIn(needle, out)
        # static CSS/JS may mention marker classes; the rendered SVG body must not contain markers
        body = html[html.index("<body"):]
        self.assertNotIn('class="stop-gate', body)
        self.assertNotIn('class="stoppage-summary-link', html)
        self.assertNotIn('href="#human-gates"', html)
        self.assertNotIn('id="human-gates"', html)

    def test_existing_example_svg_matches_v020_baseline(self):
        # v0.1.2 / v0.2.0 rendering of the webhook example, compared by SHA-256 of the SVG.
        import hashlib
        svg = render_svg(load_map_file(EXAMPLE), theme="default")
        self.assertEqual(
            hashlib.sha256(svg.encode("utf-8")).hexdigest(),
            "5d625b2200b1e21abe43af61c2256f16c77af37b27513b7fab7008b218dda749",
        )


if __name__ == "__main__":
    unittest.main()
