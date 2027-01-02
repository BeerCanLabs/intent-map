"""Tests for Intent Map v0.8.0: handoff completeness."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cli.map import main as cli_main
from core.convert import normalize_epic_map
from core.derive import derive_epic_schedule
from core.handoff import SCHEMA_MAX_CHARS, sample_output_problem
from core.validate import check_map
from render.html import render_html
from render.layout import compute_epic_layout
from render.svg import render_svg
from render.theme import BUILTIN_THEMES, load_theme

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "complete-handoff.json"
WEBHOOK = ROOT / "examples" / "webhook-delivery.json"


def _load(path: Path = EXAMPLE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _proposed() -> dict:
    doc = _load()
    doc["approval"]["state"] = "proposed"
    return doc


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli_main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def _view(doc: dict) -> dict:
    res = check_map(doc)
    assert res["ok"], res["errors"]
    return res["view"]


class TestMarkerAndSamples(unittest.TestCase):
    def test_example_is_clean(self):
        res = check_map(_load())
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["warnings"], [])

    def test_bad_marker_rejected(self):
        doc = _load()
        doc["handoff"] = True
        self.assertTrue(any("handoff must be" in e for e in check_map(doc)["errors"]))

    def test_missing_samples_name_each_demo(self):
        doc = _load()
        del doc["demos"][0]["sample_output"]
        del doc["demos"][2]["sample_output"]
        errs = check_map(doc)["errors"]
        self.assertTrue(any("demo d1" in e and "no sample_output" in e for e in errs), errs)
        self.assertTrue(any("demo d3" in e and "no sample_output" in e for e in errs), errs)
        self.assertFalse(any("demo d2" in e for e in errs), errs)

    def test_empty_and_placeholder_samples_rejected(self):
        bad = ["", "   \n\t", "TBD", "todo", "N/A", "...", "<sample output>", "[insert here]",
               "Placeholder", "TODO: fill in the record later", "Lorem ipsum dolor sit amet, consectetur",
               "ok", "TBD - waiting on the stakeholder for details"]
        for body in bad:
            doc = _load()
            doc["demos"][0]["sample_output"]["body"] = body
            res = check_map(doc)
            self.assertFalse(res["ok"], repr(body))
            self.assertTrue(any("demo d1" in e for e in res["errors"]), res["errors"])

    def test_sample_repeating_description_rejected(self):
        doc = _load()
        doc["demos"][0]["sample_output"]["body"] = doc["demos"][0]["observable"]
        self.assertFalse(check_map(doc)["ok"])

    def test_concrete_samples_accepted(self):
        demo = _load()["demos"][0]
        for body in ("manifest:\n  files:\n    - name: a.csv\n      rows: 12",
                     "1. Open Settings.\n2. The new 'Quiet hours' toggle is under Notifications.",
                     '{"status": "todo", "id": "task_12", "title": "Water plants"}'):
            d = dict(demo, sample_output={"heading": "Result", "body": body})
            self.assertIsNone(sample_output_problem(d), body)

    def test_restated_decision_warns(self):
        doc = _load()
        doc["demos"][0]["acceptance_criteria"].append(doc["upfront_decisions"][0]["answer"])
        res = check_map(doc)
        self.assertTrue(res["ok"])
        self.assertTrue(any("restates a decision" in w for w in res["warnings"]))

    def test_unmarked_proposed_map_warns_only(self):
        doc = _load(WEBHOOK)
        for d in doc["demos"]:
            d.pop("sample_output", None)
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any('"handoff"' in w for w in res["warnings"]))
        doc["approval"]["state"] = "approved"
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(any('"handoff"' in w for w in res["warnings"]))

    def test_initiative_unaffected(self):
        res = check_map(_load(ROOT / "examples" / "platform-modernization.json"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["warnings"], [])


class TestContracts(unittest.TestCase):
    def test_long_schema_and_notes(self):
        doc = _load()
        c = doc["shared_contract"][0]
        self.assertGreater(len(json.dumps(c["schema"])), 300)
        c["notes"] = "A long note about this contract. " * 20
        self.assertTrue(check_map(doc)["ok"])
        for fmt, text in (("yaml", "type: object\nrequired: [id]\n"), ("protobuf", 'syntax = "proto3";\nmessage Hold { string id = 1; }')):
            c["schema"], c["schema_format"] = text, fmt
            self.assertTrue(check_map(doc)["ok"])

    def test_bad_schema_rejected(self):
        for bad in ("", "  ", {}, [], 5, "x" * (SCHEMA_MAX_CHARS + 1)):
            doc = _load()
            doc["shared_contract"][0]["schema"] = bad
            self.assertFalse(check_map(doc)["ok"], repr(bad)[:40])

    def test_schema_url_safety(self):
        for good in ("https://example.com/a.json", "schemas/a.json", "../shared/a.yaml"):
            doc = _load()
            doc["shared_contract"][2]["schema_url"] = good
            self.assertTrue(check_map(doc)["ok"], good)
        for bad in ("javascript:alert(1)", "http://example.com/a", "//evil.test/a", "data:text/html,x", "file:///etc/passwd", ""):
            doc = _load()
            doc["shared_contract"][2]["schema_url"] = bad
            self.assertFalse(check_map(doc)["ok"], bad)

    def test_unsafe_link_rendered_as_text(self):
        doc = _view(_load())
        doc["shared_contract"][2]["schema_url"] = "javascript:alert(1)"
        self.assertNotIn('href="javascript:', render_html(doc))
        self.assertNotIn('href="javascript:', render_svg(doc))

    def test_rendering(self):
        v = _view(_load())
        html = render_html(v)
        self.assertIn('<details class="contract-schema">', html)
        self.assertIn("CREATE TABLE notice_log", html)
        self.assertIn('href="https://example.com/library/branch-calendar.schema.json"', html)
        svg = render_svg(v)
        self.assertIn("contract-schema-svg", svg)
        self.assertIn("CREATE TABLE notice_log", svg)
        self.assertIn("https://example.com/library/branch-calendar.schema.json", svg)

    def test_layout_unchanged(self):
        doc = _view(_load())
        bare = copy.deepcopy(doc)
        for c in bare["shared_contract"]:
            for k in ("schema", "schema_format", "schema_url"):
                c.pop(k, None)
        th = load_theme("default")
        self.assertEqual(compute_epic_layout(doc, th), compute_epic_layout(bare, th))
        self.assertEqual(render_svg(doc, embedded=True), render_svg(bare, embedded=True))


class TestTermsAndEdges(unittest.TestCase):
    def test_unknown_fields(self):
        for key in ("defined_terms", "edge_cases"):
            doc = _load()
            doc[key][0]["bogus"] = 1
            self.assertTrue(any("unknown fields" in e for e in check_map(doc)["errors"]))

    def test_unknown_demo(self):
        doc = _load()
        doc["edge_cases"][0]["applies_to"] = ["d99"]
        self.assertTrue(any("d99" in e for e in check_map(doc)["errors"]))

    def test_order(self):
        v = _view(_load())
        html = render_html(v)
        idx = [html.index(s) for s in ('id="intent"', 'id="decisions"', 'id="defined-terms"', 'id="edge-cases"', 'id="shared-contract-title"', 'id="cold-read"')]
        self.assertEqual(idx, sorted(idx))
        svg = render_svg(v)
        idx = [svg.index(s) for s in ('class="intent-block"', 'class="decisions-svg"', 'class="defined-terms-svg"', 'class="edge-cases-svg"', 'class="shared-contract-svg"', 'class="cold-read-svg"')]
        self.assertEqual(idx, sorted(idx))
        self.assertIn("detail-edge-cases", html)

    def test_empty_lists_render_like_absent(self):
        base = _view(_load(WEBHOOK))
        empty = dict(copy.deepcopy(base), defined_terms=[], edge_cases=[])
        self.assertEqual(render_svg(base), render_svg(empty))
        strip = lambda h: re.sub(r'<script type="application/json" id="map-data">.*?<\/script>', "", h, flags=re.S)
        self.assertEqual(strip(render_html(base)), strip(render_html(empty)))


class TestColdRead(unittest.TestCase):
    def test_missing_on_approved(self):
        doc = _load()
        del doc["cold_read"]
        self.assertTrue(any("no cold_read" in e for e in check_map(doc)["errors"]))
        doc["approval"]["state"] = "proposed"
        res = check_map(doc)
        self.assertTrue(res["ok"])
        self.assertTrue(any("no cold_read" in w for w in res["warnings"]))

    def test_unresolved_listed(self):
        doc = _load()
        g = doc["cold_read"]["guesses"][0]
        del g["resolution"], g["resolution_kind"]
        errs = check_map(doc)["errors"]
        self.assertTrue(any("1 unresolved guess" in e and g["question"] in e for e in errs), errs)

    def test_stale(self):
        doc = _load()
        doc["version"] = 3
        self.assertTrue(any("stale" in e for e in check_map(doc)["errors"]))

    def test_same_draft_resolution_ok(self):
        doc = _load()
        doc["edge_cases"].append({"case": "Branch closes early", "expected": "The deadline uses the early closing time."})
        self.assertTrue(check_map(doc)["ok"])

    def test_structure(self):
        muts = [
            lambda c: c.__setitem__("bogus", 1),
            lambda c: c["guesses"][0].__setitem__("bogus", 1),
            lambda c: c.__setitem__("at", "yesterday"),
            lambda c: c.pop("map_version"),
            lambda c: c.__setitem__("mode", "unavailable"),
            lambda c: c["guesses"][1].__setitem__("decision", "D9"),
            lambda c: c["guesses"][2].pop("resolution"),
        ]
        for m in muts:
            doc = _load()
            m(doc["cold_read"])
            self.assertFalse(check_map(doc)["ok"])

    def test_unavailable_recorded_honestly(self):
        doc = _load()
        doc["cold_read"] = {"reader": "none", "at": "2026-12-29", "map_version": 2, "mode": "unavailable",
                            "unavailable_reason": "No second agent or session is possible here.", "guesses": []}
        v = _view(doc)
        self.assertIn("no fresh reader available", render_html(v))
        self.assertIn("no fresh reader available", render_svg(v))

    def test_unmarked_approved_without_cold_read(self):
        doc = _load(WEBHOOK)
        doc["approval"]["state"] = "approved"
        self.assertTrue(check_map(doc)["ok"])

    def test_cli_flow(self):
        with tempfile.TemporaryDirectory() as td:
            doc = _proposed()
            del doc["cold_read"]
            p = Path(td) / "m.json"
            p.write_text(json.dumps(doc))
            rc, out, _ = _cli("cold-read", str(p))
            self.assertEqual(rc, 0)
            self.assertIn("END RESULT", out)
            self.assertIn('"library-holds"', out)
            g = Path(td) / "g.json"
            g.write_text(json.dumps([{"question": "Is the shelf label case-sensitive?", "where": "d1"},
                                     {"question": "Which channel wins?", "where": "d2"},
                                     {"question": "What sort order is used?", "where": "d3"}]))
            rc, out, err = _cli("cold-read", str(p), "--record", str(g), "--reader", "Fresh agent", "--at", "2026-12-29")
            self.assertEqual(rc, 0, err)
            self.assertEqual(_load(p)["cold_read"]["map_version"], 2)
            self.assertEqual(_cli("cold-read", str(p), "--resolve", "1", "--resolution", "Labels are uppercase.")[0], 0)
            self.assertEqual(_cli("cold-read", str(p), "--resolve", "2", "--decision", "D2")[0], 0)
            self.assertEqual(_cli("cold-read", str(p), "--resolve", "3", "--kind", "left_to_builder")[0], 2)
            self.assertEqual(_cli("cold-read", str(p), "--resolve", "3", "--kind", "left_to_builder", "--resolution", "Any stable order works.")[0], 0)
            done = _load(p)
            done["approval"]["state"] = "approved"
            self.assertTrue(check_map(done)["ok"], check_map(done)["errors"])
            rc, out, _ = _cli("cold-read", str(p))
            self.assertNotIn('"cold_read"', out)
            self.assertEqual(_cli("cold-read", str(p), "--unavailable", "No other session is possible.")[0], 0)
            self.assertEqual(_load(p)["cold_read"]["mode"], "unavailable")


class TestRenderingAndCompatibility(unittest.TestCase):
    def test_all_themes_deterministic(self):
        v = _view(_load())
        for t in BUILTIN_THEMES:
            svg = render_svg(v, theme=t)
            ET.fromstring(svg)
            self.assertEqual(svg, render_svg(v, theme=t))
            self.assertEqual(render_html(v, theme=t), render_html(v, theme=t))

    def test_escaping(self):
        x = '<img src=x onerror="alert(1)">'
        doc = _load()
        doc["defined_terms"][0] = {"term": x, "definition": x}
        doc["edge_cases"][0].update(case=x, expected=x)
        doc["shared_contract"][1].update(schema=x, schema_format="<b>fmt</b>", notes=x)
        doc["cold_read"]["reader"] = x
        doc["cold_read"]["guesses"][0].update(question=x, where=x, resolution=x)
        v = _view(doc)
        html, svg = render_html(v), render_svg(v)
        body = html.split('id="map-data"')[0]
        for out in (body, svg):
            self.assertNotIn('<img src=x', out)
            self.assertIn('&lt;img src=x', out)
            self.assertNotIn("<b>fmt</b>", out)
            self.assertNotIn("<B>FMT</B>", out)
        ET.fromstring(svg)

    def test_round_trips(self):
        doc = _load()
        keys = ("handoff", "defined_terms", "edge_cases", "cold_read", "shared_contract")
        derived = derive_epic_schedule(doc)
        conv, _ = normalize_epic_map(doc)
        html = render_html(_view(doc))
        raw = re.search(r'<script type="application/json" id="map-data">(.*?)<\/script>', html, re.S).group(1)
        back = json.loads(raw)
        for other in (derived, conv, back):
            for k in keys:
                self.assertEqual(other[k], doc[k], k)

    def test_existing_renders_identical(self):
        hashes = json.loads((ROOT / "tests" / "fixtures" / "v070-render-hashes.json").read_text())
        for key, want in hashes.items():
            f, theme, fmt = key.split("|")
            v = _view(_load(ROOT / f))
            out = render_html(v, theme=theme) if fmt == "html" else render_svg(v, theme=theme)
            self.assertEqual(hashlib.sha256(out.encode("utf-8")).hexdigest(), want, key)

    def test_existing_maps_accept_progress(self):
        with tempfile.TemporaryDirectory() as td:
            doc = _load(WEBHOOK)
            doc["approval"]["state"] = "approved"
            p = Path(td) / "w.json"
            p.write_text(json.dumps(doc))
            self.assertEqual(_cli("progress", str(p), "--demo", "1", "--state", "in_progress")[0], 0)
            self.assertEqual(_cli("complete", str(p), "--demo", "1")[0], 0)

    def test_narrow_svg_tables_not_clipped(self):
        doc = _load()
        doc["demos"] = doc["demos"][:1]
        doc["lanes"] = doc["lanes"][:1]
        doc["edges"] = []
        doc["phases"] = doc["phases"][:1]
        for c in doc["shared_contract"]:
            c["owner_slice"], c["consumers"] = "slice-holds", ["slice-holds"]
        for u in doc["upfront_decisions"]:
            u["applies_to"] = ["d1"]
        for e in doc["edge_cases"]:
            e.pop("applies_to", None)
        v = _view(doc)
        map_w = compute_epic_layout(v, load_theme("default"))["width"]
        svg = render_svg(v)
        root = ET.fromstring(svg)
        w = float(root.get("width"))
        self.assertGreater(w, map_w)
        self.assertGreaterEqual(w, 966)
        self.assertEqual(float(ET.fromstring(render_svg(v, embedded=True)).get("width")), map_w)

    def test_schema_and_docs(self):
        schema = _load(ROOT / "schemas" / "epic-map-v4.schema.json")
        for k in ("handoff", "defined_terms", "edge_cases", "cold_read"):
            self.assertIn(k, schema["properties"])
        cp = schema["properties"]["shared_contract"]["items"]["properties"]
        for k in ("schema", "schema_format", "schema_url"):
            self.assertIn(k, cp)
        for f in ("SKILL.md", "README.md", "references/data-contract.md"):
            text = (ROOT / f).read_text(encoding="utf-8")
            for k in ("handoff", "sample_output", "schema_url", "defined_terms", "edge_cases"):
                self.assertIn(k, text, (f, k))


if __name__ == "__main__":
    unittest.main()
