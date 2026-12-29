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

## Demo Actions and Classification (`demos[].actions[]`)
Each action is `{ id, summary, user_facing, user_sees?, execution }`:
- `user_facing` (boolean): `true` when someone using the product normally would see or experience this result.
- `user_sees` (optional, 5–300 chars): what a person can see or experience; only allowed with `user_facing: true`.
- `execution`: `"USER_FACING"` when `user_facing` is `true`, otherwise `"SYSTEM"`.
- A demo is `USER_FACING` when any action is. Neither value pauses work or requires sign-off.
- Legacy actions saved before v0.7.0 (`driver`, `surfaces`, `intervention`, optional `ambiguous` and `human_eyes`, and `execution` `INTERACTIVE` / `DETERMINISTIC`) remain valid. Without `user_facing` they keep their recorded classification, mapped to `USER_FACING` / `SYSTEM`. With `user_facing`, the legacy fields are ignored.
- Theme badge keys are `USER_FACING` and `SYSTEM`; the legacy `INTERACTIVE` and `DETERMINISTIC` keys are accepted as aliases.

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
- Each action has `driver`, `execution`, `surfaces`, and `summary` (10–300 chars). Closure keeps these original values; they are separate from demo classification.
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

## Optional Progress Tracking & Sign-Off (`demos[].completed`, `demos[].progress`, `demos[].sign_off`)

An approved `epic-map-v3` (`approval.state: "approved"`) tracks live delivery across four mutually exclusive states:

1. **Completed (`demos[].completed: true`)** — the only way to mark a demo done. Optional `demos[].sign_off` records verification details:
   ```json
   "sign_off": {
     "by": "Maya Chen",
     "on_behalf_of": "the stakeholder team",
     "at": "2026-12-22",
     "note": "Verified balanced ledger entries in staging."
   }
   ```
   - `by` (non-empty string) and `at` (valid ISO 8601 date `YYYY-MM-DD` or date-time) are required; `on_behalf_of` and `note` are optional; unknown fields are rejected.
   - `sign_off` without `completed: true` is a validation **error**.
   - `sign_off` is optional for every demo, User-facing or System, and a completed demo without it emits **no warning**. `cli/map.py complete` never requires `--signed-off-by`, and running it with `--signed-off-by` on an already completed demo records the sign-off without clearing completion.
2. **In progress (`demos[].progress.state: "in_progress"`)** — actively being built:
   ```json
   "progress": { "state": "in_progress", "since": "2026-12-26" }
   ```
   - `since` is optional (valid ISO 8601 date or date-time). `waiting_on` and `reason` are **disallowed** when `state` is `"in_progress"`.
3. **Waiting (`demos[].progress.state: "waiting"`)** — blocked on someone or something **outside** the map:
   ```json
   "progress": {
     "state": "waiting",
     "waiting_on": "Finance operations",
     "reason": "Confirm the daily automated refund cap before enabling instant payouts.",
     "since": "2026-12-19"
   }
   ```
   - `waiting_on` (person, role, or team) and `reason` (one short sentence) are required; `since` is optional (ISO 8601 date or date-time); unknown fields are rejected.
   - Waiting on another demo is **not** `waiting` (dependency edges already express that). `waiting` is also distinct from `human_steps[]` (planned stops vs. what is stuck right now).
4. **Not started** — neither `completed: true` nor `progress`.

Rules:
- A demo with both `completed: true` and `progress` is a validation **error**.
- Recording or clearing `completed`, `progress`, or `sign_off` is progress, not a plan change: it never changes `version` and never resets `approval.state`.
- On a map whose `approval.state` is not `"approved"`, `completed: true` or `progress` emits a **warning** (not an error), draws nothing, and keeps the data so badges reappear if the map is approved again.
- `completed`, `progress`, and `sign_off` are independent of the legacy free-text `status` / `status_tone` pill and never affect `USER_FACING` / `SYSTEM` classification.
- `derive`, `convert`, and HTML round-trip preserve `completed`, `progress`, and `sign_off`.
