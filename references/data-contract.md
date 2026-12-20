# Data Contract (`epic-map-v3` & `initiative-map-v1`)

Schemas live in `schemas/`:
- `schemas/epic-map-v3.schema.json`
- `schemas/initiative-map-v1.schema.json`
- `schemas/map-theme-v1.schema.json`

## Backward Compatibility
`core/convert.py` automatically accepts and normalizes:
- **`epic-map-v1`** (YAML or JSON — parsed using a built-in stdlib YAML subset parser, zero PyYAML required)
- **`epic-map-v2`** (JSON)
- **`epic-map-v3`** (JSON)

Use `python3 cli/map.py convert <input> --out <output.json>` to upgrade v1/v2 maps to v3.

## What `epic-map-v3` Adds Over `v2`
- `demos[].value_statement` (required plain-language user value)
- `demos[].sample_output` (optional monospace output / walkthrough snippet)
- `demos[].acceptance_criteria` (optional string list)
- `demos[].status` & `status_tone` (optional status pill in detail panel)
- `epic.repo` & `initiative_ref` (optional links back to repo / initiative)
- `shared_contract[]` (optional cross-slice contract table: `name`, `kind`, `value_or_signature`, `owner_slice`, `consumers[]`, optional `notes`)

## Optional Epic Closure (`closure`)
An optional top-level `closure` object on `epic-map-v3` records the epic's exit confirmation. It is not a lane or a demo, and no edge may point at it.
- `title` (required, 3–140 chars), `owner` (optional, 1–80 chars)
- `criteria` (required, non-empty list of strings, each 5–300 chars)
- `check` (required action object, `execution: "DETERMINISTIC"`)
- `confirm` (required action object, `execution: "INTERACTIVE"`)
- Each action has `driver`, `execution`, `surfaces`, and `summary` (10–300 chars).
The validator enforces these limits, rejects unknown fields, and rejects a demo whose id is `closure`. The renderer draws it as a dashed footer below the slice grid.
