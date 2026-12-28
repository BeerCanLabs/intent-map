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

## Optional Decisions (`upfront_decisions` and inline `human_steps`)
An optional root-level `upfront_decisions[]` array on `epic-map-v3` records decisions that must be answered before the map itself is approved, such as a freeze window, a fallback identity policy, or a scope boundary. Maps without it stay valid and render exactly as before.
- `id` (required slug, unique within `upfront_decisions[]`)
- `question` (required, 10-300 chars)
- `why_needed` (optional, 5-300 chars)
- `options` (optional, 2-6 strings, each 1-120 chars)
- `owner` (optional, 1-80 chars): a role label
- `status` (optional): `"open"` | `"answered"`; omitted means `"open"`
- `answer` (optional, 1-300 chars)
- `code` (optional, pattern `D1`, `D2`, ...): display code; defaults to `D1`, `D2`, ... in array order
- `applies_to` (optional, non-empty list of demo id slugs): demos where the decision is carried out; each must match a `demos[].id`

Unknown fields are rejected. `upfront_decisions[]` is preserved by `convert` for v3 maps and by the HTML round-trip. `validate` emits non-blocking warnings when a decision is `"answered"` without an answer, and when upfront decisions remain open while the map is not approved. When `approval.state` is `"approved"` and any upfront decision remains open, `validate` fails with the error `"Epic is marked approved while N upfront decision(s) remain open"`. The visual map renders first, followed below by the **Intent** block and a unified **Decisions** table (`#`, `Status`, `Decision`, `Dependencies`, `Expected input`, `Applies to`, `Owner`) combining `upfront_decisions[]` (`None (upfront)`) and inline `human_steps[]` items with `kind: "decision"` (which also accept optional `expected_input` and `depends_on`), plus `D`-number tags on the cards named in `applies_to` and a header pill that links to `#decisions` in HTML.

## Optional Human Gates & Actions (`demos[].human_steps`)
An optional `human_steps[]` array on an `epic-map-v3` demo records human touchpoints around the demo that are not proof of completed work. Maps without it stay valid and render exactly as before.
- `id` (required slug, unique within the demo's `human_steps[]`)
- `kind` (required): `"approval"` | `"decision"` | `"manual-action"` | `"acceptance"`
- `when` (required): `"before"` | `"if-needed"`
- `summary` (required, 10–300 chars)
- `reason` (optional, 5–300 chars): why a person is needed or what triggers an `if-needed` step
- `owner` (optional, 1–80 chars): a role label such as `"Repository admin"` or `"Release approver"`
- `skippable` (optional boolean, default `false`): meaningful on `kind: "acceptance"`; a skippable acceptance does not stop the flow
- `risk_acknowledged` (optional, 5-300 chars): required when `skippable` is `true`

Unknown fields are rejected. `human_steps[]` is preserved by `convert` for v3 maps and by the HTML round-trip, and never affects `demo_execution`. The renderer shows `before` steps as hard-stop gates on the flow line before the demo and `if-needed` steps as dashed markers below the card (never as badges inside the card), a stoppage count in the header, a "Human gates & actions" section in the demo tray, and a "Human Gates & Actions" table below the map.

## Optional Demo Completion (`demos[].completed`)
An optional boolean `completed` on an `epic-map-v3` demo records progress on an **approved** map (`approval.state: "approved"`), so the approved map works as a visual tracker of what is done.
- `true`: the demo has been demonstrated as done. Its card shows a green check, and the header shows a progress count such as `3/8 demos done`.
- Omitted or `false`: not completed; nothing is drawn.
- Mark or clear completion with `python3 cli/map.py complete <map.json> --demo <id-or-number> [--demo ...] [--clear]`, or edit the JSON directly. The command refuses to mark demos done while the map is not approved; clearing is always allowed.
- Recording or clearing completion is progress, not a plan change: it does not change `version` and does not reset `approval.state`.
- `completed` must be a boolean; any other value is an error. `completed: true` on a map whose `approval.state` is not `"approved"` is a **warning**, not an error, and no check is drawn until the map is approved. The flag is kept so a reopened review does not lose recorded progress.
- `completed` is independent of the free-text `status` / `status_tone` detail-panel pill, which keeps working as before, and never affects `DETERMINISTIC` / `INTERACTIVE` classification.
- `derive` and the HTML round-trip preserve `completed`.
