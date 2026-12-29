"""Unit tests for core.classify, core.convert, core.derive, and core.validate."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.classify import classify_action, demo_execution
from core.convert import load_map_file, normalize_epic_map, parse_simple_yaml, v1_to_v3, v2_to_v3
from core.derive import derive_epic_schedule, derive_initiative_layers, longest_chain_depths
from core.validate import check_epic_map, check_initiative_map, check_map, outcome_problem


class TestClassify(unittest.TestCase):
    def test_system_action(self):
        ex, rules = classify_action({
            "user_facing": False,
            "summary": "Run a SQL query to confirm the schema change occurred",
        })
        self.assertEqual(ex, "SYSTEM")
        self.assertEqual(rules, [])

    def test_user_facing_action(self):
        ex, rules = classify_action({
            "user_facing": True,
            "summary": "Assert the new field shows up on the checkout form",
        })
        self.assertEqual(ex, "USER_FACING")
        self.assertTrue(rules)

    def test_legacy_ambiguous_action_keeps_recorded_class(self):
        ex, rules = classify_action({
            "driver": "harness-driven",
            "surfaces": ["api"],
            "intervention": "none",
            "ambiguous": True,
            "execution": "INTERACTIVE",
            "summary": "Check the status payload and make sure it looks right",
        })
        self.assertEqual(ex, "USER_FACING")
        self.assertTrue(len(rules) > 0)

    def test_unlabeled_on_screen_result_is_user_facing(self):
        ex, _ = classify_action({
            "driver": "harness-driven",
            "surfaces": ["api"],
            "intervention": "none",
            "summary": "Verify rendered status badge shows green on screen",
        })
        self.assertEqual(ex, "USER_FACING")

    def test_demo_rollup_any_user_facing_wins(self):
        actions = [
            {"user_facing": False, "summary": "Run automated API test suite expecting exit code 0"},
            {"user_facing": True, "summary": "Assert the receipt is shown on the order page"},
        ]
        ex, _ = demo_execution(actions)
        self.assertEqual(ex, "USER_FACING")

    def test_demo_rollup_all_system(self):
        actions = [
            {"user_facing": False, "summary": "Run ship-boundary allowlist check over repository configuration"},
            {"user_facing": False, "summary": "Assert zero dev-only files in JSON manifest response"},
        ]
        ex, rules = demo_execution(actions)
        self.assertEqual(ex, "SYSTEM")
        self.assertEqual(rules, [])


class TestDerive(unittest.TestCase):
    def test_longest_chain_front_loaded(self):
        depths = longest_chain_depths(
            ["a", "b", "c", "d"],
            [{"from": "a", "to": "b"}, {"from": "a", "to": "c"}, {"from": "b", "to": "d"}, {"from": "c", "to": "d"}],
        )
        self.assertEqual(depths, {"a": 1, "b": 2, "c": 2, "d": 3})

    def test_cycle_raises_value_error(self):
        with self.assertRaises(ValueError):
            longest_chain_depths(["a", "b"], [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}])

    def test_derive_epic_schedule_orders_by_phase(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        scrambled = copy.deepcopy(doc)
        for d in scrambled["demos"]:
            d["phase"] = 99
            d["demo"] = 99
        derived = derive_epic_schedule(scrambled)
        phases = {d["id"]: d["phase"] for d in derived["demos"]}
        nums = {d["id"]: d["demo"] for d in derived["demos"]}
        self.assertEqual(phases, {"d1": 1, "d2": 1, "d3": 1, "d4": 2, "d5": 2, "d6": 3})
        self.assertEqual(nums, {"d1": 1, "d2": 2, "d3": 3, "d4": 4, "d5": 5, "d6": 6})


class TestConvert(unittest.TestCase):
    def test_yaml_subset_parser_v1_to_v3(self):
        sample_yaml = """
kind: epic-map
template: epic-map-v1
version: 1
epic:
  id: sample-v1
  number: 986
  title: Sample V1 Epic
  outcome: A team member runs the CLI check and gets a clean verification report.
stories: ["#101"]
slices:
  - id: s1
    demo: 1
    name: Run CLI check
    phase: 1
    demo_line: Run the CLI check and verify exit code 0.
    observable: Automated manifest check exits 0 with zero drift.
    stories: ["#101"]
    actions:
      - id: a1
        summary: Run manifest check against repository config and assert exit code 0
        driver: harness-driven
        execution: DETERMINISTIC
        surfaces: [config]
        intervention: none
phases:
  - phase: 1
    working: CLI check passes cleanly with zero errors.
edges: []
"""
        parsed = parse_simple_yaml(sample_yaml)
        v3 = v1_to_v3(parsed)
        self.assertEqual(v3["template"], "epic-map-v3")
        self.assertEqual(v3["version"], 1)
        res = check_epic_map(v3)
        self.assertTrue(res["ok"], res["errors"])

    def test_v2_to_v3_preserves_fields(self):
        v2 = {
            "kind": "epic-map",
            "template": "epic-map-v2",
            "version": 2,
            "epic": {
                "id": "v2-upgrade",
                "number": 500,
                "title": "V2 Upgrade Test",
                "outcome": "Users can export their report as CSV from the CLI.",
            },
            "approval": {"required": True, "state": "proposed"},
            "lanes": [{"id": "s1", "name": "Export CLI", "kind": "slice"}],
            "phases": [{"phase": 1, "working": "CSV export CLI works end to end."}],
            "demos": [
                {
                    "id": "d1",
                    "demo": 1,
                    "name": "Export CSV via CLI",
                    "lane_id": "s1",
                    "phase": 1,
                    "demo_line": "Run export command and check CSV schema.",
                    "observable": "Automated CLI outputs CSV rows with exit code 0.",
                    "actions": [
                        {
                            "id": "a1",
                            "summary": "Execute export CLI over sample config and assert exit code 0",
                            "driver": "harness-driven",
                            "execution": "DETERMINISTIC",
                            "surfaces": ["config"],
                            "intervention": "none",
                        }
                    ],
                }
            ],
            "edges": [],
        }
        v3 = v2_to_v3(v2)
        self.assertEqual(v3["template"], "epic-map-v3")
        self.assertEqual(v3["demos"][0]["value_statement"], v2["demos"][0]["demo_line"])
        res = check_epic_map(v3)
        self.assertTrue(res["ok"], res["errors"])


class TestValidate(unittest.TestCase):
    def test_webhook_delivery_example_valid(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])

    def test_platform_modernization_example_valid(self):
        doc = load_map_file(ROOT / "examples" / "platform-modernization.json")
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])

    def test_rejects_no_user_facing_outcome(self):
        self.assertIsNotNone(outcome_problem("No user-facing change, internal refactor only"))
        self.assertIsNone(outcome_problem("An adopter installs the package and sees zero personal hardcoding."))

    def test_rejects_non_front_loaded_phase(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        doc["demos"][0]["phase"] = 2
        res = check_epic_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("phase 1" in e or "longest dependency chain" in e for e in res["errors"]))

    def test_rejects_initiative_with_approval_required(self):
        doc = load_map_file(ROOT / "examples" / "platform-modernization.json")
        doc["approval"]["required"] = True
        res = check_initiative_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("no approval gate" in e.lower() for e in res["errors"]))

    def test_rejects_initiative_with_single_epic(self):
        doc = load_map_file(ROOT / "examples" / "platform-modernization.json")
        doc["epics"] = doc["epics"][:1]
        doc["edges"] = []
        res = check_initiative_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("two epics" in e.lower() or "2" in e for e in res["errors"]))


if __name__ == "__main__":
    unittest.main()
