"""Unit tests for backlog stress-test fixes: classify, strict validation, layout, SVG contract, CLI, derive."""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from core.classify import classify_action, demo_execution
from core.convert import load_map_file
from core.derive import derive_epic_schedule, derive_initiative_layers
from core.validate import check_epic_map, check_initiative_map, check_map
from render.html import render_html
from render.layout import compute_initiative_layout
from render.svg import render_svg
from render.theme import load_theme

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / 'cli' / 'map.py'


class TestConsoleClassifyFix(unittest.TestCase):
    def test_console_product_noun_in_automated_check_is_deterministic(self):
        for summary in (
            "Assert the staging cluster has no legacy console service running",
            "Run sign-in and api checks against the gateway skipping the console",
            "Verify the static console bundle sha256 matches the release manifest",
        ):
            cls, rules = classify_action({
                "driver": "harness-driven",
                "surfaces": ["config"],
                "intervention": "none",
                "summary": summary,
            })
            self.assertEqual(cls, "DETERMINISTIC", f"{summary!r} triggered {rules}")
            self.assertEqual(rules, [])

    def test_explicit_console_ui_or_surface_stays_interactive(self):
        cls1, _ = classify_action({
            "driver": "harness-driven",
            "surfaces": ["console"],
            "intervention": "none",
            "summary": "Print summary table to the terminal for review",
        })
        self.assertEqual(cls1, "INTERACTIVE")
        cls2, _ = classify_action({
            "driver": "harness-driven",
            "surfaces": ["api"],
            "intervention": "none",
            "summary": "Check the browser console for warning messages",
        })
        self.assertEqual(cls2, "INTERACTIVE")
        cls3, _ = classify_action({
            "driver": "human-driven",
            "surfaces": ["ui"],
            "intervention": "person",
            "summary": "Open the console screen in the browser and sign in",
        })
        self.assertEqual(cls3, "INTERACTIVE")


class TestInitiativeStrictValidationAndWorkstreams(unittest.TestCase):
    def _init_doc(self):
        return copy.deepcopy(load_map_file(ROOT / "examples" / "platform-modernization.json"))

    def test_rejects_unknown_nested_fields(self):
        doc = self._init_doc()
        doc["epics"][0]["titel"] = "Typo field"
        res = check_initiative_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("unknown fields" in e and "titel" in e for e in res["errors"]))

        doc2 = self._init_doc()
        doc2["tracks"][0]["extra_key"] = 123
        res2 = check_initiative_map(doc2)
        self.assertFalse(res2["ok"])
        self.assertTrue(any("unknown fields" in e for e in res2["errors"]))

    def test_enforces_epic_summary_max_length_320(self):
        doc = self._init_doc()
        doc["epics"][0]["summary"] = "x" * 321
        res = check_initiative_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("320" in e for e in res["errors"]))

    def test_validates_number_and_workstream_kind_and_renders_clean_label(self):
        doc = self._init_doc()
        doc["epics"][0]["kind"] = "workstream"
        doc["epics"][0]["child_issues"] = ["#301", "#302", "#303"]
        doc["epics"][1]["kind"] = "workstream"
        doc["epics"][1].pop("number", None)
        doc["epics"][1]["child_issues"] = ["#401", "#402"]
        res = check_initiative_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        svg = render_svg(doc, theme="default")
        self.assertIn("Workstream · #201", svg)
        self.assertIn("Workstream · 2 issues", svg)

        bad = self._init_doc()
        bad["epics"][0]["number"] = 0
        self.assertFalse(check_initiative_map(bad)["ok"])

    def test_backlog_dump_advisory_warning(self):
        doc = {
            "kind": "initiative-map",
            "template": "initiative-map-v1",
            "version": 1,
            "initiative": {"id": "big-backlog", "title": "Whole Backlog", "summary": "Everything in one map without splitting tracks."},
            "approval": {"required": False},
            "layers": [{"layer": 1, "summary": "All items dumped into Layer 1 with zero dependencies."}],
            "tracks": [{"id": f"t{i}", "kind": "track", "name": f"Track {i}"} for i in range(1, 5)],
            "epics": [
                {"id": f"item-{i}", "number": 100 + i, "title": f"Backlog item {i}", "track_id": f"t{(i % 4) + 1}", "layer": 1, "summary": f"Independent backlog item {i} with no dependencies."}
                for i in range(1, 13)
            ],
            "edges": [],
        }
        res = check_initiative_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("split each unrelated track" in w.lower() for w in res["warnings"]), res["warnings"])


class TestEpicSchemaAndGuardrails(unittest.TestCase):
    def _epic_doc(self):
        return copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))

    def test_flexible_story_ids_accepted(self):
        doc = self._epic_doc()
        doc["demos"][0]["stories"] = ["S1", "S1.1", "S12", "US-4", "#104", "PROJ-12"]
        res = check_epic_map(doc)
        self.assertTrue(res["ok"], res["errors"])

        doc["demos"][0]["stories"] = ["not a valid story"]
        self.assertFalse(check_epic_map(doc)["ok"])

    def test_slice_consolidation_warning_for_too_many_slices(self):
        doc = self._epic_doc()
        doc["lanes"] = [{"id": f"s{i}", "name": f"Slice {i}", "kind": "slice"} for i in range(1, 9)]
        doc["phases"] = [{"phase": 1, "working": "Eight separate single-demo slices all running in phase 1."}]
        base_demo = doc["demos"][0]
        doc["demos"] = []
        for i in range(1, 9):
            dm = copy.deepcopy(base_demo)
            dm["id"] = f"d{i}"
            dm["demo"] = i
            dm["lane_id"] = f"s{i}"
            dm["phase"] = 1
            dm["actions"][0]["id"] = f"d{i}-a1"
            dm["actions"][1]["id"] = f"d{i}-a2"
            doc["demos"].append(dm)
        doc["edges"] = []
        doc["shared_contract"] = []
        res = check_epic_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("parallel slices" in w.lower() for w in res["warnings"]), res["warnings"])


class TestVisualAndLayoutFixes(unittest.TestCase):
    def test_no_dark_double_border_in_standalone_or_embedded_svg(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        standalone = render_svg(doc, theme="default", embedded=False)
        self.assertNotIn('class="card-focus"', standalone)
        embedded = render_svg(doc, theme="default", embedded=True)
        self.assertIn('class="card-focus" aria-hidden="true" opacity="0"', embedded)

    def test_standalone_svg_includes_shared_contract(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        standalone = render_svg(doc, theme="default", embedded=False)
        self.assertIn('class="shared-contract-svg"', standalone)
        self.assertIn("X-Webhook-Signature", standalone)
        self.assertIn('class="slice-chip-svg"', standalone)
        embedded = render_svg(doc, theme="default", embedded=True)
        self.assertNotIn('class="shared-contract-svg"', embedded)

    def test_html_contract_kind_column_no_midword_wrap_css(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        html = render_html(doc, theme="default")
        self.assertIn(".contract-table th:nth-child(2), .contract-table td:nth-child(2)", html)
        self.assertIn("white-space: nowrap;", html)
        self.assertIn("word-break: normal;", html)

    def test_initiative_dense_layer_no_squished_cards_or_ellipsis(self):
        doc = {
            "kind": "initiative-map",
            "template": "initiative-map-v1",
            "version": 1,
            "initiative": {"id": "dense-test", "title": "Dense Layer Test", "summary": "Dense layer with 6 cards in Track 1 and 2 cards in Track 2."},
            "approval": {"required": False},
            "layers": [{"layer": 1, "summary": "Layer 1 with multiple parallel tracks."}],
            "tracks": [
                {"id": "t1", "kind": "track", "name": "Track One"},
                {"id": "t2", "kind": "track", "name": "Track Two"},
            ],
            "epics": [
                {"id": f"e{i}", "number": 100 + i, "title": f"Long epic title number {i} for verification", "track_id": "t1", "layer": 1, "summary": "Summary for dense track one item."}
                for i in range(1, 7)
            ] + [
                {"id": "p1", "number": 201, "title": "Get APIs healthy and matched up with metrics", "track_id": "t2", "layer": 1, "summary": "Summary for track two item one."},
                {"id": "p2", "kind": "workstream", "title": "Other open platform reliability items", "track_id": "t2", "layer": 1, "summary": "Summary for track two item two."},
            ],
            "edges": [],
        }
        layout = compute_initiative_layout(doc, load_theme("default"))
        for card in layout["cards"]:
            self.assertGreaterEqual(card["w"], 240, f"card {card['epic']['id']} was squished to {card['w']}px")
            self.assertNotIn("…", " ".join(card["title_lines"]))

    def test_initiative_status_badges_do_not_use_cursor_icon(self):
        doc = load_map_file(ROOT / "examples" / "platform-modernization.json")
        svg = render_svg(doc, theme="default")
        self.assertIn('data-icon="check"', svg)
        self.assertIn('data-icon="dot"', svg)
        self.assertNotIn('data-icon="cursor"', svg)


class TestCLIAndDeriveFixes(unittest.TestCase):
    def _run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True)

    def test_unknown_theme_friendly_error_no_traceback(self):
        r = self._run_cli("render", str(ROOT / "examples" / "webhook-delivery.json"), "--theme", "nonexistent-theme")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("default, paper, dark", r.stderr)

    def test_classify_on_initiative_map_friendly_error(self):
        r = self._run_cli("classify", "--file", str(ROOT / "examples" / "platform-modernization.json"))
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("Initiative Maps do not have demo execution classifications", r.stderr)

    def test_derive_regenerates_phase_descriptions_when_demos_shift(self):
        doc = copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))
        # Unchanged schedule preserves original phase working text
        same = derive_epic_schedule(doc)
        self.assertEqual(same["phases"][0]["working"], doc["phases"][0]["working"])
        # Shifting d1 into phase 2 (via d2 -> d1) changes phase 1 & 2 membership
        doc["edges"].append({"from": "d2", "to": "d1", "label": "prep", "intent": "Demo 1 now waits for Demo 2 to prepare state."})
        shifted = derive_epic_schedule(doc)
        self.assertNotEqual(shifted["phases"][0]["working"], doc["phases"][0]["working"])
        self.assertIn("Phase 1 delivers:", shifted["phases"][0]["working"])



class TestSliceIndependenceHardRule(unittest.TestCase):
    GANTT_1025 = Path("/workspace/intent-map-test/after-fixes/epic-1025-after.json")

    def _epic_doc(self):
        return copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))

    def _edge(self, src, dst):
        return {"from": src, "to": dst, "label": "waits on", "intent": "Downstream demo waits for the upstream demo to finish first."}

    def test_examples_pass_with_zero_errors_and_zero_warnings(self):
        for name in ("webhook-delivery.json", "platform-modernization.json"):
            res = check_map(load_map_file(ROOT / "examples" / name))
            self.assertTrue(res["ok"], (name, res["errors"]))
            self.assertEqual(res["errors"], [])
            self.assertEqual(res["warnings"], [], name)

    def test_cross_slice_edge_is_hard_error(self):
        doc = self._epic_doc()
        # d1 is slice-1, d4 is slice-2
        doc["edges"].append(self._edge("d1", "d4"))
        res = check_epic_map(doc)
        self.assertFalse(res["ok"])
        msgs = " ".join(res["errors"])
        self.assertIn("violates slice independence", msgs)
        self.assertIn("slices must be independent parallel lanes", msgs)
        self.assertIn("`slice-1` -> `slice-2`", msgs)

    def test_merge_to_slice_edge_is_hard_error(self):
        doc = self._epic_doc()
        # Add an independent merge-lane demo m0 in Phase 1 and point it at d2 (slice-2).
        m0 = copy.deepcopy(next(d for d in doc["demos"] if d["id"] == "d6"))
        m0["id"] = "m0"
        m0["phase"] = 1
        m0["name"] = "Early merge check"
        for i, act in enumerate(m0["actions"], start=1):
            act["id"] = f"m0-a{i}"
        m0.pop("stories", None)
        doc["demos"].append(m0)
        doc["edges"].append(self._edge("m0", "d2"))
        order = sorted(doc["demos"], key=lambda d: (d["phase"], d["demo"]))
        for i, d in enumerate(order, start=1):
            d["demo"] = i
        res = check_epic_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("violates slice independence" in e and "`m0 -> d2`" in e for e in res["errors"]), res["errors"])

    def test_slice_starting_after_phase_1_is_hard_error(self):
        doc = self._epic_doc()
        # Move slice-3's first demo (d3) later by making it depend on d1 in another slice,
        # and re-derive so phases are front-loaded.
        doc["edges"].append(self._edge("d1", "d3"))
        doc = derive_epic_schedule(doc)
        res = check_epic_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("starts in Phase" in e and "instead of Phase 1" in e for e in res["errors"]), res["errors"])

    def test_within_slice_and_slice_to_merge_edges_stay_legal(self):
        doc = self._epic_doc()
        lanes = {d["id"]: d["lane_id"] for d in doc["demos"]}
        self.assertEqual(lanes["d2"], lanes["d4"])
        res = check_epic_map(doc)
        self.assertTrue(res["ok"], res["errors"])

    def test_old_gantt_chart_1025_is_rejected(self):
        if not self.GANTT_1025.exists():
            self.skipTest("stress-test artifact not present on this box")
        res = check_map(json.loads(self.GANTT_1025.read_text()))
        self.assertFalse(res["ok"])
        self.assertTrue(any("violates slice independence" in e for e in res["errors"]))
        self.assertTrue(any("starts in Phase" in e for e in res["errors"]))

    def test_initiative_tracks_may_have_cross_track_edges(self):
        doc = copy.deepcopy(load_map_file(ROOT / "examples" / "platform-modernization.json"))
        res = check_initiative_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(any("slice independence" in e for e in res["errors"]))



if __name__ == "__main__":
    unittest.main()
