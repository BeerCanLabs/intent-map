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

## Optional Human Gates & Actions (`demos[].human_steps`)
An optional `human_steps[]` array on an `epic-map-v3` demo records human touchpoints around the demo that are not proof of completed work. Maps without it stay valid and render exactly as before.
- `id` (required slug, unique within the demo's `human_steps[]`)
- `kind` (required): `"approval"` | `"decision"` | `"manual-action"`
- `when` (required): `"before"` | `"if-needed"`
- `summary` (required, 10–300 chars)
- `reason` (optional, 5–300 chars): why a person is needed or what triggers an `if-needed` step
- `owner` (optional, 1–80 chars): a role label such as `"Repository admin"` or `"Release approver"`

Unknown fields are rejected. `human_steps[]` is preserved by `convert` for v3 maps and by the HTML round-trip, and never affects `demo_execution`. The renderer shows `before` steps as hard-stop gates on the flow line before the demo and `if-needed` steps as dashed markers below the card (never as badges inside the card), a stoppage count in the header, a "Human gates & actions" section in the demo tray, and a "Human Gates & Actions" table below the map.
