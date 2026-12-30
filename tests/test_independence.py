"""Tests for Intent Map v0.9.0: parallel-demo independence reasons."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cli.map import main as cli_main
from core.convert import normalize_epic_map
from core.derive import derive_epic_schedule
from core.independence import REASON_MAX_CHARS, reason_problem, uncovered_parallel_demos
from core.validate import check_map
from render.html import render_html
from render.svg import render_svg

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "complete-handoff.json"
PROGRESS = ROOT / "examples" / "order-refunds-progress.json"

REASON_1 = "Uses its own fixture data and does not read anything the deadline demo records."
REASON_4 = "Shelf labels are read from the branch calendar, which the deadline demo never changes."


def _load(path: Path = EXAMPLE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli_main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def _parallel(marked: bool = True) -> dict:
    """complete-handoff with a second Phase 1 demo stacked in the Hold Readiness slice."""
    doc = _load()
    if not marked:
        doc.pop("handoff", None)
    extra = copy.deepcopy(doc["demos"][0])
    extra.update(
        id="d4", demo=3, name="Shelf label on ready holds",
        demo_line="Scanning a reserved copy onto a shelf records the shelf label on the ready hold.",
        observable="A copy scanned onto shelf B-4 records shelf B-4 on its ready hold.",
        value_statement="Members are told exactly which shelf holds their book.",
    )
    extra["sample_output"] = {"heading": "Ready hold record", "body": "hold_id: hld_2041\nshelf: B-4\nbranch_id: north"}
    doc["demos"].insert(1, extra)
    doc["demos"][3]["demo"] = 4
    return doc


def _indep(msgs):
    return [m for m in msgs if "independent_because" in m]


class TestParallelRule(unittest.TestCase):
    def test_base_example_has_no_parallel_stack(self):
        self.assertEqual(uncovered_parallel_demos(_load()), [])
        self.assertEqual(check_map(_load())["warnings"], [])

    def test_missing_reason_errors_on_marked_map(self):
        res = check_map(_parallel())
        self.assertFalse(res["ok"])
        errs = _indep(res["errors"])
        self.assertEqual(len(errs), 1, res["errors"])
        self.assertIn("Demo 1 (d1)", errs[0])
        self.assertIn("Demo 3 (d4)", errs[0])
        self.assertIn("slice-holds", errs[0])

    def test_reason_on_each_demo_satisfies_rule(self):
        doc = _parallel()
        doc["demos"][0]["independent_because"] = REASON_1
        doc["demos"][1]["independent_because"] = REASON_4
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(_indep(res["warnings"]), [])

    def test_reason_on_only_one_demo_still_fails(self):
        doc = _parallel()
        doc["demos"][0]["independent_because"] = REASON_1
        res = check_map(doc)
        self.assertFalse(res["ok"])
        errs = _indep(res["errors"])
        self.assertEqual(len(errs), 1)
        self.assertTrue(errs[0].startswith("Demo 3 (d4):"), errs[0])

    def test_arrow_satisfies_rule(self):
        # Adding the missing dependency and deriving moves d4 to Phase 2, so the stack is gone.
        doc = _parallel()
        doc["edges"].append({"from": "d1", "to": "d4", "label": "ready hold",
                             "intent": "The shelf label is recorded on the ready hold the deadline demo creates."})
        derived = derive_epic_schedule(doc)
        d4 = next(d for d in derived["demos"] if d["id"] == "d4")
        self.assertEqual(d4["phase"], 2)
        res = check_map(derived)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(_indep(res["errors"]), [])

    def test_arrow_inside_same_cell_covers_both_ends(self):
        # A hand-edited map that keeps an arrow inside one cell fails the phase rule, but the
        # arrow still counts for the independence rule, so only the phase error is reported.
        doc = _parallel()
        doc["edges"].append({"from": "d1", "to": "d4", "label": "ready hold",
                             "intent": "The shelf label is recorded on the ready hold the deadline demo creates."})
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertEqual(_indep(res["errors"]), [])

    def test_placeholders_rejected(self):
        for bad in ["", "   ", "TBD", "todo", "N/A", "independent", "No dependencies", "<reason>",
                    "[reason here]", "TODO: explain", "parallel", "same as above", "x"]:
            doc = _parallel()
            doc["demos"][0]["independent_because"] = bad
            doc["demos"][1]["independent_because"] = REASON_4
            res = check_map(doc)
            self.assertFalse(res["ok"], repr(bad))
            self.assertTrue(_indep(res["errors"]), repr(bad))

    def test_multiline_long_and_non_string_rejected(self):
        for bad in ["Line one of the reason\nline two of the reason", "a" * 20 + "\r\n" + "b" * 20,
                    "word " * 60, 42, ["a reason here now"]]:
            doc = _parallel()
            doc["demos"][0]["independent_because"] = bad
            doc["demos"][1]["independent_because"] = REASON_4
            self.assertFalse(check_map(doc)["ok"], repr(bad))
        self.assertIsNone(reason_problem({"independent_because": ("reads its own fixture data " * 20)[:REASON_MAX_CHARS].strip()}))
        self.assertIsNotNone(reason_problem({"independent_because": "reads its own fixture data " * 20}))

    def test_reason_repeating_demo_name_rejected(self):
        doc = _parallel()
        doc["demos"][1]["independent_because"] = "Shelf label on ready holds"
        self.assertIsNotNone(reason_problem(doc["demos"][1]))

    def test_bad_reason_is_error_on_unmarked_map_too(self):
        doc = _parallel(marked=False)
        doc["demos"][0]["independent_because"] = "TBD"
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("placeholder" in e for e in res["errors"]), res["errors"])

    def test_unmarked_map_only_warns(self):
        res = check_map(_parallel(marked=False))
        self.assertTrue(res["ok"], res["errors"])
        warns = _indep(res["warnings"])
        self.assertEqual(len(warns), 1)
        self.assertIn("warning only", warns[0])

    def test_existing_progress_example_warns_and_stays_valid(self):
        res = check_map(_load(PROGRESS))
        self.assertTrue(res["ok"], res["errors"])
        warns = _indep(res["warnings"])
        self.assertEqual(len(warns), 1)
        self.assertIn("d5", warns[0])
        self.assertIn("d6", warns[0])

    def test_demos_in_different_lanes_same_phase_are_not_a_stack(self):
        # d1 and d2 are both Phase 1 but in different slices; slices are independent by rule.
        doc = _load()
        self.assertEqual(doc["demos"][0]["phase"], doc["demos"][1]["phase"])
        self.assertNotEqual(doc["demos"][0]["lane_id"], doc["demos"][1]["lane_id"])
        self.assertEqual(uncovered_parallel_demos(doc), [])

    def test_solo_demo_reason_is_allowed(self):
        doc = _load()
        doc["demos"][0]["independent_because"] = REASON_1
        self.assertTrue(check_map(doc)["ok"])

    def test_cli_validate_reports_error(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.json"
            p.write_text(json.dumps(_parallel()))
            rc, out, err = _cli("validate", str(p))
            self.assertNotEqual(rc, 0)
            self.assertIn("independent_because", out + err)


class TestRenderingAndRoundTrip(unittest.TestCase):
    def _with_reasons(self):
        doc = _parallel()
        doc["demos"][0]["independent_because"] = REASON_1
        doc["demos"][1]["independent_because"] = 'Shelf <b>labels</b> & "calendar" are read independently of deadlines.'
        return doc

    def test_tray_shows_escaped_reason(self):
        doc = self._with_reasons()
        html = render_html(check_map(doc)["view"])
        self.assertIn("Independent because", html)
        self.assertIn("'<p>' + esc(demo.independent_because.trim()) + '</p></div>'", html)
        raw = re.search(r'<script type="application/json" id="map-data">(.*?)<\/script>', html, re.S).group(1)
        self.assertNotIn("</b>", raw)  # "</" is escaped so the JSON cannot close the script element
        self.assertIn("<\/b>", raw)
        self.assertIn("Shelf <b>labels</b>", json.loads(raw)["demos"][1]["independent_because"])
        self.assertNotIn("<b>labels</b>", html.split('id="map-data"')[0])

    def test_layout_and_svg_unchanged_by_reason(self):
        # Standalone SVG has no tray, so reasons never change it; card layout and routing stay the same.
        base = _parallel(marked=False)
        doc = _parallel(marked=False)
        doc["demos"][0]["independent_because"] = REASON_1
        doc["demos"][1]["independent_because"] = REASON_4
        self.assertEqual(render_svg(check_map(base)["view"]), render_svg(check_map(doc)["view"]))
        plain_html = render_html(check_map(base)["view"])
        with_html = render_html(check_map(doc)["view"])
        svg_of = lambda h: re.search(r'<svg.*?</svg>', h, re.S).group(0)
        self.assertEqual(svg_of(plain_html), svg_of(with_html))

    def test_existing_renders_identical(self):
        hashes = json.loads((ROOT / "tests" / "fixtures" / "v070-render-hashes.json").read_text())
        for key, want in hashes.items():
            f, theme, fmt = key.split("|")
            v = check_map(_load(ROOT / f))["view"]
            out = render_html(v, theme=theme) if fmt == "html" else render_svg(v, theme=theme)
            self.assertEqual(hashlib.sha256(out.encode("utf-8")).hexdigest(), want, key)

    def test_round_trips_preserve_reason(self):
        doc = self._with_reasons()
        want = {d["id"]: d.get("independent_because") for d in doc["demos"]}
        derived = derive_epic_schedule(doc)
        conv, _ = normalize_epic_map(doc)
        html = render_html(check_map(doc)["view"])
        raw = re.search(r'<script type="application/json" id="map-data">(.*?)<\/script>', html, re.S).group(1)
        back = json.loads(raw)
        for other in (derived, conv, back):
            self.assertEqual({d["id"]: d.get("independent_because") for d in other["demos"]}, want)

    def test_schema_has_field(self):
        schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        prop = schema["properties"]["demos"]["items"]["properties"]["independent_because"]
        self.assertEqual(prop["maxLength"], REASON_MAX_CHARS)


if __name__ == "__main__":
    unittest.main()
