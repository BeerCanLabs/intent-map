# Data Contract (`epic-map-v4` & `initiative-map-v1`)

Schemas live in `schemas/`:
- `schemas/epic-map-v4.schema.json` (current Epic Map schema, v0.13.0+)
- `schemas/epic-map-v3.schema.json` (previous Epic Map schema, still supported)
- `schemas/initiative-map-v1.schema.json`
- `schemas/map-theme-v1.schema.json`

## Backward Compatibility
`core/convert.py` and `core/validate.py` accept:
- **`epic-map-v1`** (YAML or JSON — stdlib parser, zero PyYAML required)
- **`epic-map-v2`** (JSON)
- **`epic-map-v3`** (JSON — validates cleanly; missing `demos[].output` produces a compatibility warning)
- **`epic-map-v4`** (JSON — current format; `demos[].output` is required)

Use `python3 cli/map.py convert <input> --to v4 --out <output.json>` to upgrade any v1/v2/v3 map to v4.

## Outputs, Default Home, and Plain-Outcome Test Cases (v0.13.0)

Maps set **intent, outcomes, done tests, and where results land**. Agents own the plan, steps, tools, and test methods — do not add fields that tell an agent how to work.

### Per-demo `output` (required in `epic-map-v4`)
Every demo carries an `output` object with three required fields:
- `kind`: one of `code`, `decision-record`, `report`, `dataset`, `document`.
- `location`: an `https://` URL or relative path, or a placeholder (such as `"TBD"`, `"TBD — file.md"`, or `"<link>"`) until the demo is completed. Unsafe links (`javascript:`, `data:`, `http:`, `file:`, `//`) are always rejected. Once a demo is completed with a real link/path, its green check in both SVG and HTML links directly to the resolved output.
- `done_test` (10–500 chars, non-placeholder): what the output must contain to count as done.

### Optional map-level `output_home`
Top-level `output_home` (optional, `https://` base URL or relative directory path) sets a single default home for non-code outputs (`decision-record`, `report`, `dataset`, `document`).
- When `output_home` is set, relative non-code `output.location` paths resolve beneath it.
- When `output_home` is omitted, bare non-code filenames fall back to **`docs/outputs/`** (explicit paths with a directory segment stay as written).
- `code` outputs and full `https://` URLs are never prefixed by `output_home`.

### Defaults by kind of work
- **Spike** → `decision-record`: question, options tried, findings, recommendation.
- **Research** → `report`: findings with sources.
- **Analysis** → `dataset` (or `report`): the data plus a written finding.

### Per-demo `test_cases[]` (optional)
Plain outcomes only: each item is `{ "given": "...", "expect": "..." }` ("given X, expect Y"). Do not include a `kind` (unit/integration/e2e/perf) or test-method field; `validate` rejects `kind` and any extra keys.

## Migrating from `epic-map-v3` to `epic-map-v4`
1. Existing `epic-map-v3` maps keep validating and rendering without changes; `validate` emits one compatibility warning listing demos that have no `output`.
2. Run `python3 cli/map.py convert my-map.json --to v4 --out my-map.json` to bump `template` to `epic-map-v4` and add starter `output` objects with `"location": "TBD"`.
3. Set each demo's real `output.kind` and `output.done_test`, optionally add top-level `output_home` and per-demo `test_cases`, and record the final link when marking a demo done with `python3 cli/map.py complete my-map.json --demo d1 --output-location <url-or-path>`.

## Epic and Initiative Titles (v0.11.0)

`validate` checks the root title: `epic.title` on an Epic Map and `initiative.title` on an Initiative Map. Surrounding whitespace is ignored, and words are separated by whitespace, so a hyphenated word such as "Self-serve" counts as one word.

- **Epic:** names the outcome, in sentence case, starting with a verb; 3–7 words and at most 50 characters. Example: "Notify members when library holds arrive".
- **Initiative:** a short noun phrase for the bigger outcome, in sentence case; 2–7 words and at most 50 characters. Example: "Self-serve service catalog".
- **Neither:** contains version numbers, ticket numbers or IDs, or dates.

| Check | `"handoff": "v1"` maps | Other maps |
|---|---|---|
| More than 50 characters or more than 7 words | Error | Warning |
| More than 140 characters | Error | Error |
| Version number (`v2`, `2.0`, `version 3`), ticket or ID (`#104`, `PROJ-123`, `issue 12`), or date (`2026-12-30`, `12/30/2026`, `December`, `Q4`, `2027`) | Error | Warning |
| Fewer than 3 words (epic) or fewer than 2 words (initiative) | Warning | Warning |
| Not sentence case: Title Case, ALL CAPS, or a lowercase first letter | Warning | Warning |
| Epic does not start with a recognized verb; initiative starts with a clear action verb | Warning | Warning |
| List-like title: two or more conjunctions (`and`, `or`, `&`, `+`, `/`, `\|`), two or more commas, a comma with a conjunction, a semicolon, or the pattern "X and Y of Z" | Warning | Warning |

Acronyms and proper nouns are allowed in sentence case. A word is treated as a proper noun when it is declared in `defined_terms` or appears capitalized mid-sentence in the epic's `outcome` or the initiative's `summary`. Initiative Maps do not use the `handoff` marker, so their title findings are warnings. An epic title is at most 140 characters in every schema version, and `validate` refuses a longer title on every map. Between 51 and 140 characters, the 50-character rule still applies: an error on maps marked `handoff: "v1"`, otherwise a warning. An initiative title is also refused above 140 characters.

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
- `demos[].sample_output` (concrete example of the end result; required on maps with `"handoff": "v1"`)
- `demos[].independent_because` (v0.9.0; optional one-line reason, 15 to 240 characters, why the demo can be shown without the other demos stacked with it in the same lane and phase finished)
- `demos[].acceptance_criteria` (optional string list)
- `demos[].status` & `status_tone` (optional status pill in detail panel)
- `epic.repo` & `initiative_ref` (optional links back to repo / initiative)
- `shared_contract[]` (optional cross-slice contract table: `name`, `kind`, `value_or_signature`, `owner_slice`, `consumers[]`, optional `notes`, `schema`, `schema_format`, `schema_url`)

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

## Handoff Completeness (v0.8.0)

### New vs existing maps (`handoff`)
- Every newly authored Epic Map carries the root marker `"handoff": "v1"`. Any other value is an error.
- Maps without `handoff` are existing maps. The new fields are optional there, and those maps keep validating, rendering byte for byte, and accepting `complete` and `progress`. A proposed `epic-map-v3` without the marker gets a non-blocking warning.
- `derive`, `convert`, and the HTML round-trip preserve all of these fields. Initiative Maps are unaffected.

### Sample outputs (`demos[].sample_output`)
`{ heading, body }`, with `body` up to 20,000 characters. On marked maps every demo needs one. `validate` names each demo whose sample is missing, empty or whitespace, a placeholder (`TBD`, `TODO`, `<sample output>`, and similar), shorter than 20 characters, or a copy of the demo's name, `demo_line`, `observable`, or `value_statement`. `acceptance_criteria` should describe the checkable result; `validate` warns when one only repeats a decision's question or answer.

Data example:
```json
"sample_output": {
  "heading": "HoldReady record",
  "body": "{\n  \"hold_id\": \"hld_2041\",\n  \"member_id\": \"mbr_118\",\n  \"title\": \"The Long Orchard\",\n  \"branch_id\": \"north\",\n  \"shelf\": \"B-4\",\n  \"pickup_deadline\": \"2027-01-09T17:00:00-07:00\"\n}"
}
```

Screen-walkthrough example:
```json
"sample_output": {
  "heading": "My holds page walkthrough",
  "body": "1. Member opens My account > My holds.\n2. A \"Ready for pickup\" group appears first:\n   The Long Orchard | North Branch, shelf B-4 | Pick up by Sat 9 Jan, 5:00 PM\n3. Below it, a \"Waiting\" group shows: Salt and Cedar | 2nd in line"
}
```

### Full shared contracts (`shared_contract[]`)
- `value_or_signature`: the short summary shown in the table.
- `schema` (optional): the full contract inline, as a JSON object or array or as text in any format (YAML, SQL, protobuf), up to 100,000 characters.
- `schema_format` (optional, 1–40 chars): a label for the inline schema's format.
- `schema_url` (optional, up to 300 chars): an `https://` URL with a host or a safe relative path, using the same link rules as Initiative Map `epic_map` links.
- `notes`: up to 5,000 characters.
- Never shorten a contract to fit the drawing.

### Defined terms and edge cases
- `defined_terms[]`: `{ term, definition }`. Record a term whenever it could be read more than one way, and define it precisely enough to apply. Terms are unique.
- `edge_cases[]`: `{ case, expected, applies_to? }`. Record unusual cases that could be read more than one way, especially boundaries, exclusions, and partial matches. Each `applies_to` entry must be an existing demo id; omit it for the whole map.
- Unknown fields are rejected.

### Cold read (`cold_read`)
`{ reader, at, map_version, mode?, unavailable_reason?, guesses[] }`
- `at`: ISO 8601 date or date-time. `map_version`: the map `version` the read covered.
- `mode`: `fresh_agent` (default), `fresh_session`, or `unavailable`. `unavailable` requires `unavailable_reason`.
- Each guess is `{ question, where, resolution?, resolution_kind?, decision? }`. `where` is a demo id or a section name.
- `resolution_kind`: `resolved`, `decision` (requires `decision`, an `upfront_decisions` id or code), or `left_to_builder` (requires `resolution` giving the reason).
- On a marked approved map, a missing or stale `cold_read` or any unresolved guess is an error. On a marked proposed map these are warnings.
- Unknown fields are rejected. See `references/cold-read.md`.

## Parallel-Demo Independence (v0.9.0)
- `demos[].independent_because`: a one-line string of 15 to 240 characters. It says why this demo can be shown without the other demos in its parallel stack finished. It may note shared files or merge conflicts, which are not demo dependencies.
- A parallel stack is a `(lane_id, phase)` cell holding 2 or more demos, the same grouping the layout uses to stack cards vertically.
- Each demo in a stack is covered when it has a valid `independent_because`, or when an edge joins it to another demo in the same cell.
- Marked maps (`"handoff": "v1"`): an uncovered demo is an error. Unmarked maps: uncovered demos are named in one warning per stack.
- A present but malformed reason is an error on every map: not a string, empty or whitespace-only, containing a line break or control character, longer than 240 characters, a placeholder (`TBD`, `N/A`, `independent`, `<reason>`, and similar), shorter than 15 characters or 3 words, or identical to the demo's `name` or `demo_line`.
- A reason on a demo that is not in a stack is allowed and shown.
- The HTML detail tray shows the reason under **Independent because**. Standalone SVG, card size, layout, and routing are unchanged. Maps without any reason render byte for byte as before.
- `derive`, `convert`, and the HTML round-trip preserve the field.

## Short "What You Should Expect" Text (v0.10.0)

`demos[].observable` is the text shown under **What you should expect from this demo** in the detail tray. Write it as one plain sentence saying what the person sees, and put the detail in `acceptance_criteria` (or in `sample_output` when it shows the end result). The schema sets no maximum length, but `validate` applies these rules:

- Longer than 250 characters (after trimming surrounding whitespace): `validate` warns and names the demo and its length.
- Longer than 1,000 characters on a map marked `"handoff": "v1"`: `validate` refuses the map.
- Longer than 1,000 characters on a map without the marker: `validate` warns only, so existing maps keep validating.

The minimum of 10 characters is unchanged.


## Schema Checks in `validate` (v0.14.0)

`validate` checks each `epic-map-v3`, `epic-map-v4`, and `initiative-map-v1` map against its own file in `schemas/`, using only the Python standard library. Length limits, patterns, types, required fields, and unknown fields in those files are enforced, and a problem already reported by the validator is not repeated. Legacy `epic-map-v1` and `epic-map-v2` maps keep their existing rules, and their epic title is still refused above 140 characters.

`validate` now enforces every limit in the schema. Older maps that break one of these limits will now fail validation; shorten the offending field or otherwise correct the map. For example, an `epic.title` longer than 140 characters now fails validation.

## Version Footer (v0.14.0)

Every rendered HTML page and standalone SVG ends with the footer `Rendered with Intent Map v<version>`. The version comes from `core/version.py`. The footer has no date or timestamp. `--no-footer` on `render` and `watch` hides it. The SVG embedded in an HTML page does not repeat the footer.
