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
    GANTT_STAIRCASE = Path("/workspace/intent-map-test/after-fixes/old-gantt-staircase.json")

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

    def test_old_gantt_chart_staircase_is_rejected(self):
        if not self.GANTT_STAIRCASE.exists():
            self.skipTest("stress-test artifact not present on this box")
        res = check_map(json.loads(self.GANTT_STAIRCASE.read_text()))
        self.assertFalse(res["ok"])
        self.assertTrue(any("violates slice independence" in e for e in res["errors"]))
        self.assertTrue(any("starts in Phase" in e for e in res["errors"]))

    def test_initiative_tracks_may_have_cross_track_edges(self):
        doc = copy.deepcopy(load_map_file(ROOT / "examples" / "platform-modernization.json"))
        res = check_initiative_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(any("slice independence" in e for e in res["errors"]))




class TestV3RetestFixes(unittest.TestCase):
    def _epic_doc(self):
        return copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))

    def _run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True)

    def test_uniform_phase_columns_and_vertical_parallel_stacking(self):
        from render.layout import compute_epic_layout
        doc = self._epic_doc()
        d1b = copy.deepcopy(doc["demos"][0])
        d1b["id"] = "d1b"
        d1b["demo"] = 7
        d1b["name"] = "Parallel sibling demo"
        d1b["actions"][0]["id"] = "d1b-a1"
        d1b["actions"][1]["id"] = "d1b-a2"
        d1b.pop("stories", None)
        doc["demos"].append(d1b)
        doc = derive_epic_schedule(doc)
        res = check_epic_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        layout = compute_epic_layout(res["view"], load_theme("default"))
        col_ws = {ph["w"] for ph in layout["phase_headers"]}
        self.assertEqual(len(col_ws), 1, f"Phase columns must have uniform width, got {col_ws}")
        card_map = {c["demo"]["id"]: c for c in layout["cards"]}
        c1, c2 = card_map["d1"], card_map["d1b"]
        self.assertEqual(c1["x"], c2["x"])
        self.assertGreaterEqual(c2["y"], c1["y"] + c1["h"] + 8)
        slice1_lane = next(l for l in layout["lanes"] if l["lane"]["id"] == "slice-1")
        self.assertGreaterEqual(slice1_lane["h"], c1["h"] + c2["h"] + 20)

    def test_merge_band_below_feeding_stack_and_slice_bands_span_chain(self):
        from render.layout import compute_epic_layout
        doc = self._epic_doc()
        layout = compute_epic_layout(doc, load_theme('default'))
        self.assertNotIn("merge-gate", render_svg(doc, theme="default"))
        feed_lanes = [l for l in layout['lanes'] if l['lane']['kind'] != 'merge']
        merge_lane = next(l for l in layout['lanes'] if l['lane']['kind'] == 'merge')
        # Merge band sits below the whole slice stack, so it never overlaps a slice band.
        feed_bottom = max(l['y'] + l['h'] for l in feed_lanes)
        self.assertGreaterEqual(merge_lane['y'], feed_bottom)
        # Each slice band spans every demo in its chain, including demos after a merge point.
        cards = {c['demo']['id']: c for c in layout['cards']}
        for fl in feed_lanes:
            lane_id = fl['lane']['id']
            for c in layout['cards']:
                if c['demo']['lane_id'] == lane_id:
                    self.assertLessEqual(cards[c['demo']['id']]['x'] + cards[c['demo']['id']]['w'], fl['x'] + fl['w'])

    def test_orphan_slice_rejected_when_merge_lane_exists(self):
        doc = self._epic_doc()
        doc["edges"] = [e for e in doc["edges"] if e["from"] != "d1"]
        res = check_epic_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(
            any("has no dependency edge into any Merge lane demo" in e and "`slice-1`" in e for e in res["errors"]),
            res["errors"],
        )

    def test_span_label_valid_in_epic_v3_and_schema(self):
        schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        self.assertIn("span_label", schema["properties"]["lanes"]["items"]["properties"])
        doc = self._epic_doc()
        for l in doc["lanes"]:
            if l["kind"] == "merge":
                l["span_label"] = "Wait for all 3 slices to finish"
        res = check_epic_map(doc)
        self.assertTrue(res["ok"], res["errors"])

    def test_strict_unknown_fields_rejected_in_epic_nested_objects(self):
        for mutator, needle in (
            (lambda d: d["lanes"][0].__setitem__("bogus_lane_key", 1), "unknown fields"),
            (lambda d: d["phases"][0].__setitem__("bogus_phase_key", 1), "unknown fields"),
            (lambda d: d["edges"][0].__setitem__("bogus_edge_key", 1), "unknown fields"),
            (lambda d: d["shared_contract"][0].__setitem__("value", "old"), "unknown fields"),
        ):
            doc = self._epic_doc()
            mutator(doc)
            res = check_epic_map(doc)
            self.assertFalse(res["ok"])
            self.assertTrue(any(needle in e for e in res["errors"]), res["errors"])

    def test_cli_missing_and_malformed_files_friendly_errors_no_traceback(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            tf.write("{bad json")
            bad_path = tf.name
        try:
            for cmd in (
                ("validate", "/nonexistent/does-not-exist.json"),
                ("classify", "--file", "/nonexistent/does-not-exist.json"),
                ("derive", "/nonexistent/does-not-exist.json"),
                ("convert", "/nonexistent/does-not-exist.json"),
                ("render", "/nonexistent/does-not-exist.json"),
                ("validate", bad_path),
                ("render", bad_path),
            ):
                r = self._run_cli(*cmd)
                self.assertNotEqual(r.returncode, 0, cmd)
                self.assertNotIn("Traceback", r.stderr, cmd)
                self.assertIn("Error:", r.stderr, cmd)
        finally:
            Path(bad_path).unlink(missing_ok=True)

    def test_derive_phase_descriptions_never_truncate_with_ellipsis(self):
        doc = self._epic_doc()
        for i in range(10):
            dm = copy.deepcopy(doc["demos"][0])
            dm["id"] = f"extra-{i}"
            dm["demo"] = 10 + i
            dm["name"] = f"Very long demonstration title number {i} covering extensive system behavior"
            dm["actions"][0]["id"] = f"extra-{i}-a1"
            dm["actions"][1]["id"] = f"extra-{i}-a2"
            dm.pop("stories", None)
            doc["demos"].append(dm)
        derived = derive_epic_schedule(doc)
        for ph in derived["phases"]:
            self.assertNotIn("...", ph["working"])
            self.assertLessEqual(len(ph["working"]), 290)

    def test_ui_inspection_console_phrase_interactive_vs_config_deterministic(self):
        cls_ui, _ = classify_action({
            "driver": "harness-driven",
            "surfaces": ["api"],
            "intervention": "none",
            "summary": "Open the console and check the fleet list is shown",
        })
        self.assertEqual(cls_ui, "INTERACTIVE")

        for summary in (
            "Verify config.json sets console origin in CORS",
            "Check deployment output for console CDN URL",
        ):
            cls_det, rules = classify_action({
                "driver": "harness-driven",
                "surfaces": ["config"],
                "intervention": "none",
                "summary": summary,
            })
            self.assertEqual(cls_det, "DETERMINISTIC", (summary, rules))


class TestPerTargetMergePoints(unittest.TestCase):
    def _layout(self, name, fn):
        return fn(load_map_file(ROOT / 'examples' / name), load_theme('default'))

    def test_multi_input_target_gets_one_join_point_and_single_inputs_are_direct(self):
        from render.layout import compute_epic_layout
        layout = self._layout('webhook-delivery.json', compute_epic_layout)
        joins = {j['target']: j for j in layout['join_nodes']}
        self.assertEqual(set(joins), {'d6'})
        self.assertEqual(sorted(joins['d6']['sources']), ['d1', 'd4', 'd5'])
        join_in = [e for e in layout['edges'] if e['kind'] == 'join-in']
        join_out = [e for e in layout['edges'] if e['kind'] == 'join-out']
        self.assertEqual(sorted(e['from'] for e in join_in), ['d1', 'd4', 'd5'])
        self.assertTrue(all(e['to'] == 'd6' for e in join_in))
        self.assertEqual(len(join_out), 1)
        self.assertEqual(join_out[0]['to'], 'd6')
        j = joins['d6']
        for e in join_in:
            self.assertAlmostEqual(e['points'][-1][0], j['x'], delta=0.2)
            self.assertAlmostEqual(e['points'][-1][1], j['y'], delta=0.2)
        direct = {(e['from'], e['to']) for e in layout['edges'] if e['kind'] == 'direct'}
        self.assertEqual(direct, {('d2', 'd4'), ('d3', 'd5')})

    def test_join_points_do_not_overlap_cards_and_no_choke_gate(self):
        from render.layout import compute_epic_layout, compute_initiative_layout
        for name, fn in (('webhook-delivery.json', compute_epic_layout), ('platform-modernization.json', compute_initiative_layout)):
            layout = self._layout(name, fn)
            svg = render_svg(load_map_file(ROOT / 'examples' / name), theme='default')
            self.assertNotIn('merge-gate', svg, name)
            self.assertNotIn('>MERGE<', svg, name)
            self.assertIn('class="merge-point"', svg, name)
            for j in layout['join_nodes']:
                for c in layout['cards']:
                    overlap = (j['x'] + j['r'] > c['x'] and j['x'] - j['r'] < c['x'] + c['w']
                               and j['y'] + j['r'] > c['y'] and j['y'] - j['r'] < c['y'] + c['h'])
                    self.assertFalse(overlap, (name, j))
                for ln in layout['lanes']:
                    if ln.get('header_layout') == 'left':
                        self.assertGreater(j['x'] - j['r'], ln['x'] + ln['label_w'], (name, j))

    def test_join_point_accessibility_attributes(self):
        svg = render_svg(load_map_file(ROOT / 'examples' / 'webhook-delivery.json'), theme='default')
        self.assertIn('class="merge-point" role="img" data-from="d1 d4 d5" data-to="d6"', svg)
        self.assertIn('<title>Merge point: d1, d4, d5 converge into d6</title>', svg)
        self.assertIn('data-edge-kind="join-out" data-from="d1 d4 d5" data-to="d6"', svg)
        html = render_html(load_map_file(ROOT / 'examples' / 'webhook-delivery.json'), theme='default')
        self.assertIn('.split(" ")', html)

    def test_post_merge_lane_labelled_as_continuing_slice_or_track(self):
        from render.layout import compute_epic_layout, compute_initiative_layout
        lay = self._layout('webhook-delivery.json', compute_epic_layout)
        self.assertEqual(lay['lane_labels']['merge-1']['tag'], 'SLICE 4')
        svg = render_svg(load_map_file(ROOT / 'examples' / 'webhook-delivery.json'), theme='default')
        self.assertIn('>SLICE 4</text>', svg)
        lay2 = self._layout('platform-modernization.json', compute_initiative_layout)
        self.assertEqual(lay2['lane_labels']['launch']['tag'], 'TRACK 4')
        svg2 = render_svg(load_map_file(ROOT / 'examples' / 'platform-modernization.json'), theme='default')
        self.assertIn('>TRACK 4</text>', svg2)
        self.assertNotIn('>MERGE</text>', svg + svg2)

if __name__ == "__main__":
    unittest.main()
