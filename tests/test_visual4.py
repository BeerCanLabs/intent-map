"""Tests for the four visual upgrades: intent header, gutter routing, neutral badges, contract chips, merge rail."""
from __future__ import annotations

import copy
import json
import re
import unittest
from pathlib import Path

from render.html import render_html
from render.layout import compute_epic_layout, compute_initiative_layout, lane_color_map
from render.svg import render_svg
from render.theme import BUILTIN_THEMES, check_theme, contrast_ratio, load_theme

ROOT = Path(__file__).resolve().parent.parent
MAPS = {
    "webhook-delivery": (ROOT / "examples" / "webhook-delivery.json", compute_epic_layout),
    "platform-modernization": (ROOT / "examples" / "platform-modernization.json", compute_initiative_layout),
}


def _doc(name):
    return json.loads(MAPS[name][0].read_text())


def _layout(name, theme="default"):
    return MAPS[name][1](_doc(name), load_theme(theme))


def _boxes(layout):
    out = {}
    for c in layout["cards"]:
        obj = c.get("demo") or c.get("epic")
        out[obj["id"]] = (c["x"], c["y"], c["w"], c["h"])
    return out


class TestIntentHeader(unittest.TestCase):
    def test_intent_eyebrow_and_block_present(self):
        for name in MAPS:
            svg = render_svg(_doc(name), theme="default")
            self.assertIn('class="intent-block"', svg, name)
            self.assertIn('class="intent-eyebrow"', svg, name)
            self.assertIn(">INTENT</text>", svg, name)
            self.assertIn('class="intent-bg"', svg, name)

    def test_intent_text_larger_and_darker_than_before(self):
        svg = render_svg(_doc("webhook-delivery"), theme="default")
        m = re.search(r'<text class="map-subtitle"[^>]*font-size="([\d.]+)" font-weight="(\d+)" fill="([^"]+)"', svg)
        self.assertIsNotNone(m)
        self.assertGreaterEqual(float(m.group(1)), 14)
        self.assertEqual(m.group(3).lower(), load_theme("default")["colors"]["text"].lower())

    def test_block_sits_above_phase_headers_and_grows_with_lines(self):
        for name in MAPS:
            layout = _layout(name)
            svg = render_svg(_doc(name), theme="default")
            m = re.search(r'<rect class="intent-bg" x="[\d.]+" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"', svg)
            bottom = float(m.group(1)) + float(m.group(2))
            self.assertLess(bottom, layout["header_y"], name)
        doc = _doc("webhook-delivery")
        base = _layout("webhook-delivery")["header_y"]
        doc["epic"]["outcome"] = " ".join([doc["epic"]["outcome"]] * 4)
        tall = compute_epic_layout(doc, load_theme("default"))
        self.assertGreater(tall["header_y"], base)
        svg = render_svg(doc, theme="default")
        subs = re.findall(r'<text class="map-subtitle"[^>]*>([^<]*)</text>', svg)
        self.assertGreaterEqual(len(subs), 5)
        self.assertNotIn("…", "".join(subs))

    def test_intent_contrast_all_themes(self):
        for t in BUILTIN_THEMES:
            c = load_theme(t)["colors"]
            self.assertGreaterEqual(contrast_ratio(c["text"], c["surfaceSubtle"]), 4.5, t)


class TestGutterRouting(unittest.TestCase):
    def test_edges_are_smooth_curved_beziers(self):
        for name in MAPS:
            edges = _layout(name)["edges"]
            self.assertTrue(edges)
            for e in edges:
                self.assertIn(" C ", e["d"], f"{name}: edge {e['from']}->{e['to']} must use smooth cubic Bezier")
                self.assertGreaterEqual(len(e["points"]), 5)

    def test_no_edge_crosses_non_endpoint_cards(self):
        for name in MAPS:
            layout = _layout(name)
            boxes = _boxes(layout)
            for e in layout["edges"]:
                endpoints = set(e["from"].split()) | set(e["to"].split())
                for sx, sy in e["points"]:
                    for cid, (bx, by, bw, bh) in boxes.items():
                        if cid in endpoints:
                            continue
                        hit = (bx + 1.0 < sx < bx + bw - 1.0 and by + 1.0 < sy < by + bh - 1.0)
                        self.assertFalse(hit, f"{name}: edge {e['from']}->{e['to']} crosses card {cid} at {(sx, sy)}")

    def test_no_stacked_coincident_vertical_segments(self):
        for name in MAPS:
            layout = _layout(name)
            vert_xs = []
            for e in layout["edges"]:
                pts = e["points"]
                for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                    if abs(x1 - x2) < 0.2 and abs(y2 - y1) > 12.0:
                        vert_xs.append((round(x1, 1), min(y1, y2), max(y1, y2)))
            self.assertEqual(vert_xs, [], f"{name}: found stacked vertical spine segments {vert_xs}")

    def test_merge_gate_incoming_nodes_are_spaced(self):
        for name in MAPS:
            layout = _layout(name)
            self.assertTrue(layout["merge_gates"], name)
            gate = layout["merge_gates"][0]
            ys = sorted(nd["y"] for nd in gate["in_nodes"])
            self.assertGreaterEqual(len(ys), 3, name)
            for a, b in zip(ys, ys[1:]):
                self.assertGreaterEqual(b - a, 12.0, f"{name}: merge gate arrival nodes are bunched")

    def test_routing_deterministic(self):
        for name in MAPS:
            a = render_svg(_doc(name), theme="default")
            b = render_svg(_doc(name), theme="default")
            self.assertEqual(a, b, name)


class TestNeutralBadges(unittest.TestCase):
    def test_execution_badges_are_neutral_with_icons(self):
        for t in BUILTIN_THEMES:
            c = load_theme(t)["colors"]
            svg = render_svg(_doc("webhook-delivery"), theme=t)
            pills = re.findall(r'<g class="pill [^"]*" data-pill-kind="(DETERMINISTIC|INTERACTIVE)" style="color: ([^"]+)">(.*?)</g></g>|<g class="pill [^"]*" data-pill-kind="(DETERMINISTIC|INTERACTIVE)".*?</text></g>', svg, re.S)
            self.assertIn('data-icon="check-box"', svg, t)
            self.assertIn('data-icon="cursor"', svg, t)
            fills = re.findall(r'<rect class="pill-bg"[^>]*fill="([^"]+)" stroke="([^"]+)"', svg)
            self.assertTrue(fills)
            for fill, stroke in fills:
                self.assertEqual(fill.lower(), c["surfaceSubtle"].lower(), t)
            lane_colors = {x.lower() for x in c["lanes"]["slice"] + [c["lanes"]["merge"]]}
            for fill, stroke in fills:
                self.assertNotIn(fill.lower(), lane_colors)

    def test_neutral_badge_contrast_all_themes(self):
        for t in BUILTIN_THEMES:
            th = load_theme(t)
            self.assertTrue(check_theme(th)["ok"], t)
            c = th["colors"]
            self.assertGreaterEqual(contrast_ratio(c["text"], c["surfaceSubtle"]), 4.5, t)
            self.assertGreaterEqual(contrast_ratio(c["background"], c["text"]), 4.5, f"{t} selected")

    def test_legend_matches_card_badges(self):
        svg = render_svg(_doc("webhook-delivery"), theme="default")
        legend = re.findall(r'<g class="pill legend-pill[^"]*".*?</text></g>', svg, re.S)
        self.assertEqual(len(legend), 2)
        for g in legend:
            self.assertIn("pill-icon", g)

    def test_detail_panel_pill_is_neutral_with_icon(self):
        html = render_html(_doc("webhook-delivery"), theme="default")
        self.assertIn("exec-pill", html)
        self.assertIn("function execIcon", html)


class TestContractChipsAndRail(unittest.TestCase):
    def test_shared_contract_chips_use_lane_colors(self):
        for name in ("webhook-delivery", "webhook-delivery"):
            doc = _doc(name)
            html = render_html(doc, theme="default")
            colors = lane_color_map(doc["lanes"], load_theme("default"))
            chips = re.findall(r'<span class="slice-chip" data-slice-id="([^"]+)" style="--chip-accent: ([^"]+)">'
                               r'<span class="slice-chip-dot" aria-hidden="true"></span>([^<]+)</span>', html)
            expected = sum(1 + len(i.get("consumers") or []) for i in doc["shared_contract"])
            self.assertEqual(len(chips), expected, name)
            for sid, color, text in chips:
                self.assertEqual(text, sid)
                self.assertEqual(color.lower(), colors[sid].lower())
            ids = {c[0] for c in chips}
            self.assertTrue(ids <= set(colors))

    def test_slice_ids_unchanged(self):
        doc = _doc("webhook-delivery")
        self.assertEqual([l["id"] for l in doc["lanes"]], ["slice-1", "slice-2", "slice-3", "merge-1"])
        layout = _layout("webhook-delivery")
        self.assertEqual([l["lane"]["id"] for l in layout["lanes"]], ["slice-1", "slice-2", "slice-3", "merge-1"])

    def test_chip_text_contrast(self):
        for t in BUILTIN_THEMES:
            c = load_theme(t)["colors"]
            self.assertGreaterEqual(contrast_ratio(c["text"], c["surface"]), 4.5, t)

    def test_merge_choke_point_gate_replaces_wait_rail(self):
        for name in MAPS:
            svg = render_svg(_doc(name), theme="default")
            self.assertIn('class="merge-gate"', svg, name)
            self.assertIn('class="merge-gate-bar"', svg, name)
            self.assertIn('class="merge-gate-pill"', svg, name)
            self.assertNotIn('class="merge-rail"', svg, name)
            self.assertNotIn("Wait for earlier", svg, name)
            layout = _layout(name)
            gate = layout["merge_gates"][0]
            for ln in layout["lanes"]:
                if ln["lane"]["kind"] == "merge":
                    self.assertGreaterEqual(ln["x"], gate["x"], name)
                else:
                    self.assertLessEqual(ln["x"] + ln["w"], gate["x"], name)

if __name__ == "__main__":
    unittest.main()
