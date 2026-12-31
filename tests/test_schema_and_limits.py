"""The schema agrees with the validator, page data cannot end its script, and a chain of any length works."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from core.convert import load_map_file
from core.derive import longest_chain_depths
from render.html import render_html

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "webhook-delivery.json"
SCHEMA = EXAMPLE.parent.parent / "schemas" / "epic-map-v3.schema.json"


class SchemaAndLimitsTest(unittest.TestCase):
    def test_the_schema_takes_what_the_validator_takes(self):
        demo = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]["demos"]["items"]["properties"]
        self.assertNotIn("maxLength", demo["observable"])
        self.assertEqual(demo["actions"]["items"]["properties"]["intervention"]["type"], "string")

    def test_no_text_of_a_map_can_end_or_open_a_script(self):
        doc = load_map_file(EXAMPLE)
        doc["epic"]["outcome"] = "a </script><!-- <script> b"
        page = render_html(doc)
        data = re.search(r'<script type="application/json" id="map-data">(.*?)</script>', page, re.DOTALL).group(1)
        self.assertNotIn("<!--", data)
        self.assertNotIn("<script", data)
        self.assertEqual(json.loads(data)["epic"]["outcome"], doc["epic"]["outcome"])

    def test_a_chain_of_any_length_gets_its_phases(self):
        ids = [f"d{n}" for n in range(5000)]
        depths = longest_chain_depths(ids, [{"from": a, "to": b} for a, b in zip(ids, ids[1:])])
        self.assertEqual((depths["d0"], depths["d4999"]), (1, 5000))
        with self.assertRaises(ValueError):
            longest_chain_depths(["a", "b"], [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}])


if __name__ == "__main__":
    unittest.main()
