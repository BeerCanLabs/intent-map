"""Tests for Intent Map v0.6.0: live demo progress tracking and optional sign-off."""
from __future__ import annotations

import copy
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

from cli.map import main as cli_main
from core.convert import normalize_epic_map
from core.derive import derive_epic_schedule
from core.validate import check_map, is_valid_iso_date_or_datetime
from render.html import render_html
from render.layout import (
    compute_epic_layout,
    format_iso_date,
    progress_counts,
    waiting_demos_of,
)
from render.svg import completion_palette, progress_palette, render_svg
from render.theme import BUILTIN_THEMES, check_theme, contrast_ratio, load_theme

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_PROGRESS = ROOT / "examples" / "order-refunds-progress.json"
EXAMPLE_WEBHOOK = ROOT / "examples" / "webhook-delivery.json"
EXAMPLE_MODERN = ROOT / "examples" / "platform-modernization.json"


def _approved_webhook() -> dict:
    doc = json.loads(EXAMPLE_WEBHOOK.read_text(encoding="utf-8"))
    doc["approval"] = {"required": True, "state": "approved"}
    return doc


def _run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli_main(list(argv))
    return rc, out.getvalue(), err.getvalue()


class TestValidationProgressAndSignOff(unittest.TestCase):
    def test_example_progress_map_valid_and_clean(self):
        doc = json.loads(EXAMPLE_PROGRESS.read_text(encoding="utf-8"))
        res = check_map(doc)
        self.assertTrue(res["ok"], f"Errors: {res['errors']}")
        # v0.9.0: Demos 5 and 6 stack in parallel in the post-merge slice, so this unmarked map gets the independence advisory.
        self.assertEqual([w for w in res["warnings"] if "independent_because" not in w], [], f"Unexpected warnings: {res['warnings']}")

    def test_iso_date_validation(self):
        for good in ("2026-12-28", "2026-01-01", "2026-12-28T15:30:00Z", "2026-12-28T15:30:00-07:00", "2026-12-28T09:05"):
            self.assertTrue(is_valid_iso_date_or_datetime(good), good)
        for bad in ("", "2026-02-30", "2026-13-01", "12/28/2026", "3 days ago", "2026-1-5", " 2026-12-28", 20261228, None):
            self.assertFalse(is_valid_iso_date_or_datetime(bad), repr(bad))

    def test_waiting_requires_waiting_on_and_reason(self):
        doc = _approved_webhook()
        doc["demos"][0]["progress"] = {"state": "waiting"}
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("waiting_on" in e for e in res["errors"]))
        self.assertTrue(any("reason" in e for e in res["errors"]))

    def test_in_progress_forbids_waiting_on_and_reason(self):
        doc = _approved_webhook()
        doc["demos"][0]["progress"] = {
            "state": "in_progress",
            "waiting_on": "Ops",
            "reason": "Should not be here",
        }
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("waiting_on" in e for e in res["errors"]))
        self.assertTrue(any("reason" in e for e in res["errors"]))

    def test_progress_rejects_unknown_fields_and_bad_state_and_bad_since(self):
        doc = _approved_webhook()
        doc["demos"][0]["progress"] = {"state": "blocked", "extra": 1, "since": "yesterday"}
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("unknown field" in e for e in res["errors"]))
        self.assertTrue(any("progress.state" in e for e in res["errors"]))
        self.assertTrue(any("progress.since" in e for e in res["errors"]))

    def test_conflict_completed_and_progress_is_error(self):
        doc = _approved_webhook()
        doc["demos"][0]["completed"] = True
        doc["demos"][0]["progress"] = {"state": "in_progress"}
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("both completed: true and progress" in e for e in res["errors"]))

    def test_unapproved_map_progress_warns_and_draws_nothing(self):
        doc = json.loads(EXAMPLE_WEBHOOK.read_text(encoding="utf-8"))
        doc["approval"] = {"required": True, "state": "proposed"}
        doc["demos"][0]["progress"] = {
            "state": "waiting",
            "waiting_on": "Release team",
            "reason": "Choose the refund limit",
            "since": "2026-12-20",
        }
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("progress" in w and "approved" in w for w in res["warnings"]))
        svg = render_svg(doc)
        html = render_html(doc)
        self.assertNotIn("demo-progress-badge", svg)
        self.assertNotIn("waiting-section-svg", svg)
        self.assertNotIn("waiting-section", html)
        # Data is preserved in HTML embedded JSON
        self.assertIn("Choose the refund limit", html)

    def test_sign_off_without_completed_is_error(self):
        doc = _approved_webhook()
        doc["demos"][0]["sign_off"] = {"by": "Maya Chen", "at": "2026-12-28"}
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("sign_off requires completed: true" in e for e in res["errors"]))

    def test_sign_off_rejects_unknown_fields_and_missing_required(self):
        doc = _approved_webhook()
        doc["demos"][0]["completed"] = True
        doc["demos"][0]["sign_off"] = {"by": "", "at": "not-a-date", "extra": "x"}
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("unknown field" in e for e in res["errors"]))
        self.assertTrue(any("sign_off.by" in e for e in res["errors"]))
        self.assertTrue(any("sign_off.at" in e for e in res["errors"]))

    def test_completed_interactive_without_sign_off_emits_no_warning(self):
        doc = _approved_webhook()
        # Find a USER_FACING demo in webhook-delivery
        from core.classify import demo_execution
        interactive = next(d for d in doc["demos"] if demo_execution(d.get("actions"))[0] == "USER_FACING")
        interactive["completed"] = True
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(any("sign_off" in w or "sign-off" in w for w in res["warnings"]), res["warnings"])


class TestCliProgressAndComplete(unittest.TestCase):
    def _write(self, td: str, doc: dict, name: str = "map.json") -> Path:
        p = Path(td) / name
        p.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        return p

    def test_progress_cli_set_clear_and_rules(self):
        with tempfile.TemporaryDirectory() as td:
            doc = _approved_webhook()
            doc["version"] = 4
            p = self._write(td, doc)

            # Set in_progress by id
            rc, out, err = _run_cli("progress", str(p), "--demo", "d1", "--state", "in_progress", "--since", "2026-12-25")
            self.assertEqual(rc, 0, err)
            loaded = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(loaded["version"], 4)
            self.assertEqual(loaded["approval"]["state"], "approved")
            self.assertEqual(loaded["demos"][0]["progress"], {"state": "in_progress", "since": "2026-12-25"})

            # Set waiting by demo number with --out
            out_p = Path(td) / "out.json"
            rc, out, err = _run_cli(
                "progress", str(p), "--demo", "2", "--state", "waiting",
                "--on", "Release team", "--reason", "Choose the refund limit",
                "--since", "2026-12-20", "--out", str(out_p),
            )
            self.assertEqual(rc, 0, err)
            loaded2 = json.loads(out_p.read_text(encoding="utf-8"))
            self.assertEqual(loaded2["demos"][1]["progress"], {
                "state": "waiting",
                "waiting_on": "Release team",
                "reason": "Choose the refund limit",
                "since": "2026-12-20",
            })

            # Multiple --demo and --clear
            rc, out, err = _run_cli("progress", str(out_p), "--demo", "d1", "--demo", "2", "--clear")
            self.assertEqual(rc, 0, err)
            cleared = json.loads(out_p.read_text(encoding="utf-8"))
            self.assertNotIn("progress", cleared["demos"][0])
            self.assertNotIn("progress", cleared["demos"][1])

    def test_progress_cli_refuses_unapproved_but_allows_clear(self):
        with tempfile.TemporaryDirectory() as td:
            doc = json.loads(EXAMPLE_WEBHOOK.read_text(encoding="utf-8"))
            doc["approval"] = {"required": True, "state": "proposed"}
            doc["demos"][0]["progress"] = {"state": "in_progress"}
            p = self._write(td, doc)

            rc, _, err = _run_cli("progress", str(p), "--demo", "d2", "--state", "in_progress")
            self.assertNotEqual(rc, 0)
            self.assertIn("approved", err)

            rc, _, err = _run_cli("progress", str(p), "--demo", "d1", "--clear")
            self.assertEqual(rc, 0, err)
            self.assertNotIn("progress", json.loads(p.read_text(encoding="utf-8"))["demos"][0])

    def test_progress_cli_refuses_completed_demo(self):
        with tempfile.TemporaryDirectory() as td:
            doc = _approved_webhook()
            doc["demos"][0]["completed"] = True
            p = self._write(td, doc)

            rc, _, err = _run_cli("progress", str(p), "--demo", "d1", "--state", "in_progress")
            self.assertNotEqual(rc, 0)
            self.assertIn("clear its completion first", err)

    def test_complete_cli_clears_progress_and_handles_sign_off(self):
        with tempfile.TemporaryDirectory() as td:
            doc = _approved_webhook()
            from core.classify import demo_execution
            det = next(d for d in doc["demos"] if demo_execution(d.get("actions"))[0] == "SYSTEM")
            inter = next(d for d in doc["demos"] if demo_execution(d.get("actions"))[0] == "USER_FACING")
            det["progress"] = {"state": "in_progress", "since": "2026-12-24"}
            inter["progress"] = {"state": "waiting", "waiting_on": "Stakeholder", "reason": "Review UI"}
            p = self._write(td, doc)

            # Complete deterministic demo without sign-off: succeeds and removes progress
            rc, _, err = _run_cli("complete", str(p), "--demo", det["id"])
            self.assertEqual(rc, 0, err)
            loaded = json.loads(p.read_text(encoding="utf-8"))
            d_det = next(d for d in loaded["demos"] if d["id"] == det["id"])
            self.assertTrue(d_det.get("completed"))
            self.assertNotIn("progress", d_det)
            self.assertNotIn("sign_off", d_det)

            # Complete a user-facing demo without --signed-off-by: allowed
            rc, _, err = _run_cli("complete", str(p), "--demo", inter["id"])
            self.assertEqual(rc, 0, err)
            d_plain = next(d for d in json.loads(p.read_text(encoding="utf-8"))["demos"] if d["id"] == inter["id"])
            self.assertTrue(d_plain.get("completed"))
            self.assertNotIn("sign_off", d_plain)

            # Reject --note with multiple --demo flags
            rc, _, err = _run_cli(
                "complete", str(p), "--demo", det["id"], "--demo", inter["id"],
                "--signed-off-by", "Maya Chen", "--note", "Shared note",
            )
            self.assertNotEqual(rc, 0)
            self.assertIn("multiple --demo", err)

            # Reject --on-behalf-of without --signed-off-by
            rc, _, err = _run_cli("complete", str(p), "--demo", det["id"], "--on-behalf-of", "the stakeholder team")
            self.assertNotEqual(rc, 0)
            self.assertIn("--signed-off-by", err)

            # Record sign-off on the already completed demo (default UTC date)
            today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            rc, _, err = _run_cli(
                "complete", str(p), "--demo", inter["id"],
                "--signed-off-by", "Maya Chen",
                "--on-behalf-of", "the stakeholder team",
                "--note", "Verified in staging",
            )
            self.assertEqual(rc, 0, err)
            loaded2 = json.loads(p.read_text(encoding="utf-8"))
            d_int = next(d for d in loaded2["demos"] if d["id"] == inter["id"])
            self.assertTrue(d_int.get("completed"))
            self.assertNotIn("progress", d_int)
            self.assertEqual(d_int["sign_off"], {
                "by": "Maya Chen",
                "on_behalf_of": "the stakeholder team",
                "at": today_utc,
                "note": "Verified in staging",
            })

            # complete --clear removes both completed and sign_off
            rc, _, err = _run_cli("complete", str(p), "--demo", inter["id"], "--clear")
            self.assertEqual(rc, 0, err)
            loaded3 = json.loads(p.read_text(encoding="utf-8"))
            d_int3 = next(d for d in loaded3["demos"] if d["id"] == inter["id"])
            self.assertNotIn("completed", d_int3)
            self.assertNotIn("sign_off", d_int3)


class TestPreservationAndRendering(unittest.TestCase):
    def test_derive_convert_and_html_roundtrip_preserve_progress_and_sign_off(self):
        doc = json.loads(EXAMPLE_PROGRESS.read_text(encoding="utf-8"))
        derived = derive_epic_schedule(doc)
        converted, _ = normalize_epic_map(doc)
        html = render_html(doc)
        m = re.search(r'<script type="application/json" id="map-data">(.*?)</script>', html, re.S)
        self.assertIsNotNone(m)
        roundtripped = json.loads(m.group(1).replace("<\\/", "</"))
        for variant in (derived, converted, roundtripped):
            by_id = {d["id"]: d for d in variant["demos"]}
            self.assertEqual(by_id["d2"]["sign_off"], doc["demos"][1]["sign_off"])
            self.assertEqual(by_id["d3"]["progress"], doc["demos"][2]["progress"])
            self.assertEqual(by_id["d4"]["progress"], doc["demos"][3]["progress"])
            self.assertEqual(by_id["d5"]["progress"], doc["demos"][4]["progress"])

    def test_all_three_themes_and_fallbacks_meet_wcag_4_5(self):
        for name in BUILTIN_THEMES:
            th = load_theme(name)
            res = check_theme(th)
            self.assertTrue(res["ok"], f"{name}: {res['errors']}")
            ppal = progress_palette(th["colors"])
            cpal = completion_palette(th["colors"])
            for label, pal in (("completion", cpal), ("inProgress", ppal["inProgress"]), ("waiting", ppal["waiting"])):
                ratio = contrast_ratio(pal["ink"], pal["fill"])
                self.assertGreaterEqual(ratio, 4.5, f"{name} {label} contrast {ratio:.2f} < 4.5")
        # Built-in fallbacks (no colors.progress key)
        for bg in ("#ffffff", "#0d1117"):
            ppal = progress_palette({"background": bg})
            for k in ("inProgress", "waiting"):
                self.assertGreaterEqual(contrast_ratio(ppal[k]["ink"], ppal[k]["fill"]), 4.5)

    def test_render_all_states_badges_header_and_page_order(self):
        doc = json.loads(EXAMPLE_PROGRESS.read_text(encoding="utf-8"))
        for theme_name in BUILTIN_THEMES:
            svg = render_svg(doc, theme=theme_name)
            html = render_html(doc, theme=theme_name)
            # Badges present
            self.assertIn('data-completed="true"', svg)
            self.assertIn('data-progress-state="in_progress"', svg)
            self.assertIn('data-progress-state="waiting"', svg)
            # Accessible labels
            self.assertIn("Demo 4 waiting on Finance operations: Confirm the daily automated refund cap", svg)
            self.assertIn("Signed off by Maya Chen for the stakeholder team, 22 Dec 2026", svg)
            # Header count (2 done, 1 in progress, 2 waiting)
            self.assertIn("2/6 demos done", svg)
            self.assertIn("1 in progress", svg)
            self.assertIn("2 waiting", svg)
            # Page order in standalone SVG: Intent -> Waiting -> Decisions -> Shared Contract -> Human Gates
            i_intent = svg.index('class="intent-block"')
            i_wait = svg.index('class="waiting-section-svg"')
            i_dec = svg.index('class="decisions-svg"')
            i_human = svg.index('class="human-steps-svg"')
            self.assertTrue(i_intent < i_wait < i_dec < i_human, f"SVG order broken in {theme_name}")
            # Page order in HTML: Intent -> Waiting -> Decisions -> Shared Contract -> Human Gates
            h_intent = html.index('id="intent"')
            h_wait = html.index('id="waiting"')
            h_dec = html.index('id="decisions"')
            h_human = html.index('id="human-gates"')
            self.assertTrue(h_intent < h_wait < h_dec < h_human, f"HTML order broken in {theme_name}")
            # Interactive jump hooks in HTML
            self.assertIn('class="waiting-row"', html)
            self.assertIn('class="waiting-summary-link"', html)
            # Deterministic output
            self.assertEqual(svg, render_svg(doc, theme=theme_name))
            self.assertEqual(html, render_html(doc, theme=theme_name))

    def test_waiting_sort_order_longest_first_no_since_last(self):
        doc = _approved_webhook()
        doc["demos"][0]["progress"] = {"state": "waiting", "waiting_on": "Team A", "reason": "No date"}
        doc["demos"][1]["progress"] = {"state": "waiting", "waiting_on": "Team B", "reason": "Newer", "since": "2026-12-25"}
        doc["demos"][2]["progress"] = {"state": "waiting", "waiting_on": "Team C", "reason": "Oldest", "since": "2026-12-10"}
        rows = waiting_demos_of(doc)
        self.assertEqual([d["id"] for d, _ in rows], [doc["demos"][2]["id"], doc["demos"][1]["id"], doc["demos"][0]["id"]])
        html = render_html(doc)
        wait_html = html[html.index('id="waiting"'):html.index('id="map-data"')]
        self.assertLess(wait_html.index("Team C"), wait_html.index("Team B"))
        self.assertLess(wait_html.index("Team B"), wait_html.index("Team A"))

    def test_escaping_of_untrusted_text(self):
        doc = _approved_webhook()
        doc["demos"][0]["completed"] = True
        doc["demos"][0]["sign_off"] = {
            "by": '<script>alert("x")</script>',
            "on_behalf_of": 'Team & "Co"',
            "at": "2026-12-28",
            "note": "<b>ok</b>",
        }
        doc["demos"][1]["progress"] = {
            "state": "waiting",
            "waiting_on": '<img src=x onerror=alert(1)>',
            "reason": 'Check "A" & <B>',
            "since": "2026-12-20",
        }
        svg = render_svg(doc)
        html = render_html(doc)
        self.assertNotIn('<script>alert("x")</script>', svg)
        self.assertNotIn('<img src=x onerror=alert(1)>', svg)
        dom_html = html.split('<script type="application/json"')[0]
        self.assertNotIn('<img src=x onerror=alert(1)>', dom_html)
        self.assertNotIn('<script>alert("x")</script>', dom_html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", dom_html)

    def test_card_layout_and_routing_unchanged_by_progress(self):
        base = _approved_webhook()
        with_prog = copy.deepcopy(base)
        with_prog["demos"][0]["completed"] = True
        with_prog["demos"][0]["sign_off"] = {"by": "Maya Chen", "at": "2026-12-28"}
        with_prog["demos"][1]["progress"] = {"state": "in_progress", "since": "2026-12-25"}
        with_prog["demos"][2]["progress"] = {"state": "waiting", "waiting_on": "Ops", "reason": "Approve quota"}
        th = load_theme("default")
        l1 = compute_epic_layout(base, th)
        l2 = compute_epic_layout(with_prog, th)
        self.assertEqual(l1["width"], l2["width"])
        self.assertEqual(l1["height"], l2["height"])
        self.assertEqual(l1["edges"], l2["edges"])
        for c1, c2 in zip(l1["cards"], l2["cards"]):
            self.assertEqual((c1["x"], c1["y"], c1["w"], c1["h"]), (c2["x"], c2["y"], c2["w"], c2["h"]))

    def test_header_omits_zeros_and_completed_only_keeps_v050_text(self):
        doc = _approved_webhook()
        doc["demos"][0]["completed"] = True
        svg_done_only = render_svg(doc)
        self.assertIn(f"1/{len(doc['demos'])} demos done", svg_done_only)
        self.assertNotIn("in progress", svg_done_only)
        self.assertNotIn("waiting", svg_done_only.lower())

        doc2 = _approved_webhook()
        doc2["demos"][0]["progress"] = {"state": "in_progress"}
        svg_inprog_only = render_svg(doc2)
        self.assertIn("1 in progress", svg_inprog_only)
        self.assertNotIn("demos done", svg_inprog_only)
        self.assertNotIn("0 waiting", svg_inprog_only)

    def test_existing_examples_have_no_progress_or_waiting_markup(self):
        for ex in (EXAMPLE_WEBHOOK, EXAMPLE_MODERN):
            doc = json.loads(ex.read_text(encoding="utf-8"))
            svg = render_svg(doc)
            html = render_html(doc)
            self.assertNotIn("demo-progress-badge", svg)
            self.assertNotIn("waiting-section-svg", svg)
            self.assertNotIn("waiting-section", html)
            self.assertNotIn("v060-only", html)


if __name__ == "__main__":
    unittest.main()
