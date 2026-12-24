# Execution Classification: DETERMINISTIC vs INTERACTIVE

Every Demo is classified strictly from its `actions[]` by `core/classify.py` (`classify_action` and `demo_execution`).

## Required Action Schema (`schemas/epic-map-v3.schema.json`)
Every entry in `demos[].actions[]` must carry these 6 required fields (plus optional `ambiguous` / `human_eyes` booleans):

```json
{
  "id": "d1-a1",
  "summary": "Publish an order.paid event and assert HTTP 200 with a valid HMAC signature",
  "driver": "harness-driven",
  "execution": "DETERMINISTIC",
  "surfaces": ["api"],
  "intervention": "none"
}
```

## Rules Enforced by `core/classify.py`
1. **Action-level classification (`classify_action`):**
   - **`DETERMINISTIC`** ONLY when ALL of the following hold:
     - `driver == "harness-driven"`
     - `intervention == "none"`
     - `surfaces` is a non-empty subset of `{"api", "config"}`
     - `summary` is at least 10 characters and contains no human-eyes interaction cues
     - Neither `ambiguous: true` nor `human_eyes: true` is set
   - **`INTERACTIVE`** if ANY of the following holds:
     - `driver == "human-driven"` or `intervention == "person"`
     - `surfaces` includes any UI surface (`"ui"`, `"display"`) or human-eyes surface (`"badge"`, `"console"`, `"message"`, `"display"`)
     - `human_eyes: true` or `ambiguous: true`
     - `summary` contains explicit human-eyes/UI cues (`status badge`, `badge`, `rendered`, `refusal message`, `browser console`, `console display/output/view/screen/ui/switcher`, `on screen`, `click`, `button`, `human eyes`, `for a person`, `a person`). Note: a bare product or service noun like `"console"` in an automated CLI/API/config check (e.g. `"Assert the staging cluster has no console service"`) does **not** force `INTERACTIVE`.
     - `summary` contains a human-judgment cue (`looks`, `look right`, `review`, `decide`, `approver`, `judge`, `human judgment`). Word boundaries apply, so `lookup` does not match.
     - The ambiguous word `form`/`forms` does **not** force `INTERACTIVE` by itself. When the labels explicitly say `harness-driven`, `api`/`config`, and `none`, it produces a **warning** instead (in `validate` output and in `classify`), so a payload such as `POST a form payload and assert 201` stays `DETERMINISTIC` but is flagged for confirmation.
   - **Gray-area tie-breaker:** Any missing/unknown field, unknown surface, empty `surfaces`, short `summary` (<10 chars), or `ambiguous: true` defaults to **`INTERACTIVE`**.

2. **Demo-level rollup (`demo_execution`):**
   - `demo_execution` inspects `actions[]` only (it does not parse `observable` text).
   - If **any** action in `actions[]` is `INTERACTIVE` (or `actions[]` is empty) → the Demo is **`INTERACTIVE`**.
   - Only when **every** action is `DETERMINISTIC` → the Demo is **`DETERMINISTIC`**.

## Examples
- `driver: "harness-driven"`, `surfaces: ["config"]`, `intervention: "none"`, `summary: "Assert the staging cluster has no legacy console service running"` → **`DETERMINISTIC`**
- `driver: "human-driven"`, `surfaces: ["ui", "badge"]`, `intervention: "person"`, `summary: "Open the Endpoint Health page, click Pause, and confirm the badge changes to Paused"` → **`INTERACTIVE`**
- `driver: "harness-driven"`, `surfaces: ["console"]`, `intervention: "none"`, `summary: "Print formatted cost table for a person to review before continuing"` → **`INTERACTIVE`** (`console` surface + human-eyes cue)

## CLI Labels
`python3 cli/map.py classify --summary "..."` requires `--driver`, `--surfaces`, and `--intervention` to be given explicitly. It no longer assumes `harness-driven`, `api`, and `none`, so an unlabeled action cannot silently pass as `DETERMINISTIC`. (`classify --file <map>` reads the labels from each action.)

- `driver: "harness-driven"`, `surfaces: ["api"]`, `intervention: "none"`, `summary: "Check the page looks right to the approver"` → **`INTERACTIVE`** (judgment cue)
- `driver: "harness-driven"`, `surfaces: ["api"]`, `intervention: "none"`, `summary: "POST a form payload and assert 201"` → **`DETERMINISTIC`** with a warning about `form`

## What Counts as a Demo Action
A demo is **not** where work is done; it is where completed work is **demonstrated as done**. Classify only the checks that prove the finished outcome:
- A person verifying completed work with their own eyes or in a UI is an `actions[]` entry and makes the demo `INTERACTIVE`.
- The final sign-off on the completed epic is `closure.confirm`, not a trailing action on the last demo.
- An approval to start work, or a human decision or coordination step, goes in `human_steps[]` (`kind: "approval"` or `"decision"`).
- A plan-level decision that must be answered before the map itself is approved, such as agreeing a freeze window, a fallback identity policy, or a scope boundary, goes in the root-level `upfront_decisions[]`, not in a demo's `human_steps[]`.
- A human action an agent cannot perform (elevated or UI-only confirmation, missing permission scope, external system step) goes in `human_steps[]` (`kind: "manual-action"`).

`demo_execution` reads `actions[]` only, so `human_steps[]` never turns a `DETERMINISTIC` demo into an `INTERACTIVE` one. `validate` emits a non-blocking warning when an `actions[]` summary reads like a pre-work approval, coordination step, or decision (for example "get ... approval", "explicit approval", "agree ... before", "ask ... to decide"); genuine verification wording such as "approve the rendered layout" or "confirm the badge looks right" is not flagged.
