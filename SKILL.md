---
name: intent-map
description: Turn a PRD or conversation into a validated, visual Epic Map (or Initiative Map for 2+ epics) with dependency-bounded Slices, front-loaded Phases, User-facing vs System demo classification, and deterministic self-contained HTML/SVG rendering.
---

# Intent Map Skill

**Intent Map** (skill slug `intent-map`, canonical repo `BeerCanLabs/intent-map`) turns intended outcomes into maps. An Intent Map represents one of two map types:
- an **Epic Map** (`epic-map-v3`) for a single epic, or
- an **Initiative Map** (`initiative-map-v1`) for work spanning 2+ epics.

The map-type names `epic-map` and `initiative-map` stay unchanged, and legacy `epic-map` v1 YAML, v2 JSON, and the GitHub issue labels `epic-map:proposed` / `epic-map:approved` remain fully supported.

Turn a PRD, design doc, or freeform verbal/text conversation into a clear, stakeholder-ready **Epic Map** (or **Initiative Map** when work spans 2+ epics) that shows:
- **What** demonstrable chunks prove each outcome as done (**Demos**)
- **Which** tracks can be built in parallel by independent agent teams (**Slices**, plus an optional post-merge slice)
- **When** each demo lands (**Phases**, computed by front-loaded ASAP longest-chain scheduling)
- **Whether** each demo's result is something people see in normal use (**User-facing**) or happens behind the scenes (**System**)

This skill is **100% portable** across Claude, Gemini, Grok, and Cursor. All validation, derivation, conversion, and rendering run locally via Python 3.10 or newer, using the standard library only (`python3 cli/map.py ...`, zero external dependencies).

---

## 0. Who Owns the Breakdown

**The agent that picks up this skill owns generating the work breakdown.** Nobody hands you a finished map: you read the PRD, issue, or conversation and decide the outcome, the demonstrations, their value statements, the dependencies, the slices, and the phases. This skill tells you **how to document that breakdown** — the structured data contract (`epic-map-v3` / `initiative-map-v1`) — so that the breakdown renders consistently for users no matter which agent produced it. The renderer only draws the structured data you wrote; it never invents or fixes the breakdown. Two agents given the same input and following the rules below should produce very similar maps.

## 0b. Breakdown Decision Procedure (run in this order)

Apply these steps in order. Each step has an explicit tie-breaker so different agents reach the same answer. Full detail and examples: `references/breakdown-rules.md`.

1. **Scope: one Epic Map or an Initiative Map?**
   - Write the outcome as one sentence: *who* can *do what* when the work ships.
   - If that sentence names **one cohesive outcome**, build **one Epic Map**, even when the work has many parallel slices or touches several components (for example a front door and a UI in the same outcome stay in one Epic Map as separate slices).
   - Use an **Initiative Map** only when the work is genuinely **two or more epics that can each ship on their own** and together deliver a larger outcome.
   - **Tie-breaker:** if you are unsure whether a part is its own epic, keep it as a slice of the one Epic Map. Never split one epic into an initiative just because it has several parallel slices.
2. **Demonstrations:** list demonstrable chunks called demos (Step 2), each with a value statement.
3. **Slices: dependency-bounded chains.**
   - A slice is a chain of demos that **one agent team can carry independently**.
   - Keep demo B in the same slice as demo A when B **cannot be shown until A is done** (B needs A's result, not just an agreed interface).
   - Split into separate slices when chains **can proceed in parallel** by building against agreed contracts.
   - **Tie-breaker:** if two demos could go either way, keep them in one slice only when the later demo needs the earlier demo's actual running result; if an agreed interface, schema, config, or artifact contract is enough, they belong in separate slices.
   - Target 2–5 parallel slices.
4. **Shared inputs: Shared Contract, not edges.**
   - If slice B only needs an **agreed interface, schema, config, or artifact contract** from slice A and can build and demo against that agreement (using fixtures or stubs), record it in `shared_contract[]` with `owner_slice` and `consumers[]`, and **do not add an edge** between the slices.
   - A dependency edge is only for (a) a demo that cannot be shown until another demo **in the same slice** is done, or (b) a demo in the post-merge slice that genuinely needs feeding slices finished.
   - Cross-slice edges between `slice` lanes are illegal and rejected by `validate`.
5. **Post-merge slice (cutover / integration):**
   - Only work that **genuinely requires several slices to be finished** — integration, cutover, end-to-end verification — goes after the merge point, as the next slice (a lane with `kind: "merge"`, rendered and labelled as the next slice, e.g. `SLICE 6`).
   - **Do not create a post-merge slice just because slices share contracts.** If no demo needs several slices actually finished, there is no post-merge slice.
   - Each post-merge demo lists explicit edges from the last demo of every slice it integrates.
   - **Tie-breaker:** if a candidate "merge" demo depends only on its own slice's chain, it stays in that slice.
6. **Phases:** `phase = 1` for a demo with no incoming edges, otherwise `1 + max(phase of its dependencies)` — the longest dependency chain within its slice. Independent work is front-loaded to Phase 1. Run `derive`.
7. **Self-check before rendering** (all must be true):
   - [ ] No edges between two `slice` lanes; edges into the post-merge slice come from slices, and nothing goes from the post-merge slice back into a slice.
   - [ ] Every shared input that another slice relies on appears in `shared_contract[]` with its owner and consumers.
   - [ ] Every `slice` starts in Phase 1 unless its own chain says otherwise (a slice starting later is a validation error).
   - [ ] The post-merge slice, if any, contains only demos that need several slices finished.
   - [ ] One cohesive outcome is one Epic Map.
   - [ ] `validate` reports 0 errors; review warnings.

---

## Step 1: Intake (PRD or Conversation)

Accept either:
- A structured PRD, GitHub issue, or design brief, **or**
- A rough verbal/text conversation where the stakeholder describes what they want.

Before drawing anything, extract:
1. **The Client-Facing Outcome** — one plain sentence naming *who* gets *what* observable capability when the epic ships. Never write internal engineering jargon ("refactor module X", "wire up hooks").
2. **Scope Check: Single Epic vs. Initiative Map (and Backlog Triage)**
   - **1 cohesive client-facing outcome** → build an **Epic Map** (`epic-map-v3`).
   - **2 or more independently shippable epics** converging toward **one cohesive shared outcome** (with real cross-layer or cross-track dependencies) → build an **Initiative Map** (`initiative-map-v1`), plus individual Epic Maps for each epic.
   - **One Cohesive Outcome per Initiative Map (Never a Whole-Backlog Dump):** When given a large repository backlog spanning multiple distinct product areas or programs (e.g., Installers, Console/UI, Agents, Platform APIs), **split each cohesive product area/program into its own separate Initiative Map**. Do NOT stuff unrelated epics into one giant backlog-dump Initiative Map where every track is just a vertical stack in Layer 1.
   - **Non-epic workstreams:** When grouping standalone issues that do not have an umbrella epic, set `"kind": "workstream"` and optional `"child_issues": ["#101", "#102"]` on the item in `epics[]` so it renders as a `Workstream` card instead of a fake `Epic #N` or raw slug.
   - **Rule:** Initiative maps are **informational only** (`approval.required: false`). Approval always happens on each individual Epic Map.
3. **Title the map (v0.11.0).** Use sentence case, with a capital first letter; acronyms (API, SSO) and proper nouns keep their capitals.
   - **Epic** (`epic.title`): name the outcome and start with a verb, 3–7 words, at most 50 characters. Write "Notify members when library holds arrive", not "Library hold pickup notices and member handover for branches".
   - **Initiative** (`initiative.title`): a short noun phrase for the bigger outcome, 2–7 words, at most 50 characters. Write "Self-serve service catalog", not "Build service catalog". Give each epic listed in the Initiative Map the same title as its Epic Map.
   - **Never** put version numbers, ticket numbers or IDs, or dates in a title; use the dedicated fields for numbers and references.
   - `validate` refuses a marked Epic Map (`"handoff": "v1"`) when the title is over 50 characters or 7 words, or contains a version, ticket, ID, or date pattern. On unmarked maps these are warnings. Verb-first, sentence case, list-like titles, and titles with too few words are warnings on every map. See `references/data-contract.md`.
4. **Mark every new Epic Map.** Every Epic Map you newly author **must** carry the root field `"handoff": "v1"`. It turns on the handoff rules: a concrete `sample_output` on every demo and a resolved `cold_read` before approval. Maps without the marker are treated as existing maps made before v0.8.0; they keep validating, rendering, and tracking progress as before. `validate` warns when a proposed map has no marker. Initiative Maps do not use the marker.

---

## Step 2: Break Work into Demonstrations

Every card on an Epic Map is a **Demonstration** — a demonstrable chunk of work that can be shown as done, NOT an internal task or code layer.

**A demo is NOT where work is done; it is where completed work is demonstrated as done.** `actions[]` lists only the checks that prove the finished outcome. Human touchpoints that are not proof of completed work belong elsewhere (see "Human touchpoints" below).

For every Demo, write:
- `title`: Short, scannable title (ideally 3–6 words)
- `value_statement`: Plain-language reason this demo matters to the user/client
- `demo_line`: One-sentence summary of the demo
- `observable`: **One plain sentence** saying what the person sees in **what you should expect from this demo**. For User-facing demos, name what a person sees or experiences and where (screen, email, notification, command-line tool, and so on). Keep it short, at most 250 characters, and put the detail (steps, data, edge cases, pass/fail conditions) in `acceptance_criteria`, or in `sample_output` when it shows the end result. `validate` warns when `observable` is longer than 250 characters. On a newly authored map (`"handoff": "v1"`) it refuses the map when `observable` is longer than 1,000 characters; maps without the marker only get a warning, so existing maps keep validating.
- `sample_output` *(required on every new map)*: `{ heading, body }` showing the **actual end result**, so another AI reading only this map does not have to guess it. Use example data, a record, a manifest, CLI output, or a concrete step-by-step walkthrough of what appears on screen and where. `validate` rejects a missing, empty, whitespace-only, or placeholder sample (such as `TBD` or `<sample output>`) and names the demo. See "Concrete Sample Outputs" below.
- `acceptance_criteria` *(optional, recommended)*: Pass/fail conditions that **describe the checkable result**. Never just restate a decision: write "A hold made ready on Monday 4 Jan has a deadline of Saturday 9 Jan at closing", not "The hold window is 5 days".
- `stories[]` *(optional)*: Story or issue refs — accepts `#123`, `PROJ-12`, or unfiled/local story IDs like `S1`, `S1.1`, `S12`, `US-4`.
- Top-level `stories` *(optional)*: the epic's full story/issue list. On `epic-map-v3` maps, whenever this list is present, `validate` enforces story coverage (`cover_stories`) as an **error**: every story in it must appear in at least one demo's `stories[]`.
- `actions[]`: Ordered list of action objects matching `schemas/epic-map-v3.schema.json` (`id`, `summary`, `user_facing`, and `execution` are required):
  ```json
  {
    "id": "d1-a1",
    "summary": "Assert the new shipping-notes field is present on the checkout form",
    "user_facing": true,
    "user_sees": "A new Shipping notes field on the checkout form",
    "execution": "USER_FACING"
  }
  ```
  - `user_facing`: `true` if someone using the product normally would see or experience this result, otherwise `false` (see Step 3).
  - `user_sees` *(optional, only with `user_facing: true`)*: plain words for what a person can see or experience. The demo tray shows it.
  - `execution`: `"USER_FACING"` when `user_facing` is `true`, otherwise `"SYSTEM"` (must match `core/classify.py`)
- `human_steps[]` *(optional)*: Human gates and actions around this demo that are **not** proof of completed work. Each entry is `{ id, kind, when, summary }` plus optional `reason` and `owner`:
  ```json
  {
    "id": "d3-h1",
    "kind": "approval",
    "when": "before",
    "summary": "Give explicit approval to transfer ledger ownership to the payments platform team",
    "reason": "The transfer is hard to reverse.",
    "owner": "Release approver"
  }
  ```
  - `kind`: `"approval"` (a person gives the go-ahead before risky or irreversible work runs) | `"decision"` (a person makes a call that comes up while the work runs; a plan-level decision that must be settled before the map is approved goes in `upfront_decisions[]` instead) | `"manual-action"` (a person must do work an agent cannot do, such as a UI-only or elevated confirmation, a missing permission scope, or a step in an external system) | `"acceptance"` (a person signs off that a result is acceptable before work moves on)
  - `when`: `"before"` (a precondition or gate) | `"if-needed"` (a conditional fallback or escalation)
  - `reason` *(optional)*: why a person is needed, or what triggers an `if-needed` step. `owner` *(optional)*: a role label such as `"Release approver"`.
  - `skippable` *(optional boolean, default `false`)*: meaningful on `kind: "acceptance"`. A skippable acceptance does not stop the flow. `validate` warns when `skippable: true` is set on another kind.
  - `risk_acknowledged` *(optional, 5-300 characters)*: the risk accepted when an acceptance is skipped. Required when `skippable: true`.
  - `human_steps[]` **never** changes the demo's `USER_FACING` / `SYSTEM` classification. Never add an `acceptance` step just because a demo is User-facing.

- `upfront_decisions[]` *(optional, root level)*: Plan-level decisions with no inline dependencies that must be answered before the map is approved. Each entry is `{ id, question }` plus optional `why_needed`, `expected_input`, `options`, `owner`, `status`, `answer`, `code`, and `applies_to`:
  ```json
  {
    "id": "agree-freeze-window",
    "question": "Which maintenance window should freeze ledger writes during the cutover?",
    "why_needed": "The window affects merchant support staffing and must be agreed before the plan is approved.",
    "options": ["Saturday 01:00-03:00 UTC", "Sunday 02:00-04:00 UTC"],
    "owner": "Operations lead",
    "status": "answered",
    "answer": "Sunday 02:00-04:00 UTC",
    "applies_to": ["d2"]
  }
  ```
  - `id`: unique slug within `upfront_decisions[]`. `question`: 10-300 characters.
  - `why_needed` *(optional)*: why it must be settled before approval. `options` *(optional)*: 2-6 choices. `owner` *(optional)*: a role label.
  - `status` *(optional)*: `"open"` (the default) or `"answered"`. `answer` *(optional)*: the recorded answer.
  - `code` *(optional)*: display code such as `"D1"`. When omitted, decisions are numbered `D1`, `D2`, ... in array order.
  - `applies_to` *(optional)*: a non-empty list of demo ids (each must exist in `demos[].id`) naming the demos where the decision is carried out.
  - `validate` warns, without failing, when a decision is `"answered"` but has no answer, and when any upfront decision is still open while the map is not yet approved. When `approval.state` is `"approved"` and any upfront decision is still open, `validate` fails with an error, because every upfront decision must be answered before the map can be approved.
  - The visual map always renders first, followed below by the **Intent** block and a unified **Decisions** table (never titled "Upfront Decisions") listing both upfront decisions (`D1`, `D2`, ... with `None (upfront)` dependencies) and in-line `human_steps[]` decisions (`kind: "decision"`, with their dependencies and `expected_input`), with columns `#`, `Status`, `Decision`, `Dependencies`, `Expected input`, `Applies to`, and `Owner`, plus a clickable header pill such as `1 open decision · 1 inline` or `2/2 decisions answered`.
  - On each demo named in `applies_to`, an **answered** decision shows a crisp `D1` tag on the card, with no stop-gate. An **open** decision shows a muted dashed `D1?` tag there. In HTML, clicking a tag scrolls to that decision's row and highlights it. Maps without `upfront_decisions[]` render exactly as before. When the bottom tags do not fit beside the reserved status badge, the card shows as many as fit and a `+N` tag. The full list is in the demo's detail tray.

- `defined_terms[]` *(root level)*: Record every term that could be read more than one way as `{ term, definition }`. Make each definition precise enough to apply, so a reader can decide whether something counts. Example: `{ "term": "Open day", "definition": "A calendar date on which the pickup branch is scheduled to be open for at least one hour." }`.
- `edge_cases[]` *(root level)*: Record unusual cases that could be read more than one way as `{ case, expected, applies_to? }`, where `applies_to` lists demo ids (omit it for the whole map). Cover **boundaries** (exactly on a limit), **exclusions** (what is left out), and **partial matches** (only some items qualify). Example: `{ "case": "Order delivered exactly 30 days ago", "expected": "The order is eligible; the window includes day 30.", "applies_to": ["d1"] }`.
  - **Defined terms** and **Edge cases** render below **Decisions**, and each is left out when empty. The demo tray also lists the edge cases that apply to that demo.

- `completed` *(optional boolean, per demo)*: Progress tracking for an **approved** map. Set `"completed": true` on a demo once that demo has been demonstrated as done; the approved map then serves as a visual tracker, drawing a green check on that demo's card. Omit it (or set `false`) while the demo is not done. See "Tracking Demo Completion" below.

**How human steps are drawn.** Every human requirement is a work stoppage, so it is never drawn as a casual badge inside a demo card. Demo cards keep their verification-only shape: `Demo N`, title, and the User-facing / System pill.
- `when: "before"` steps are **hard stops**. Each demo with one or more of them gets one bold amber stop-gate (pause icon plus `APPROVAL`, `DECISION`, `MANUAL`, or `N STOPS`) on the flow line just before the card: on the incoming arrow for a single dependency, between the join dot and the card for a merge target, or on a short entry stub at the left edge when the demo has no incoming edge (typically Phase 1).
- A default (`skippable` false or omitted) `acceptance` with `when: "before"` is a hard stop too, drawn as an `ACCEPTANCE` stop-gate.
- An `acceptance` with `skippable: true` draws **no** stop-gate and no marker, so work flows straight through. It still appears in the demo tray and the **Human Gates & Actions** table with a `Skipped · risk acknowledged` badge and its `risk_acknowledged` note, and the header counts it separately (for example `1 skipped risk`), not as a hard stop.
- `when: "if-needed"` steps are **conditional**. They do not block the arrow; they appear as a dashed amber marker hanging below the card (`if needed · manual`, or `if needed · N` for several), meaning work pauses only if triggered.
- When a map has any `human_steps[]`, the header shows a stoppage count next to the legend, such as `3 hard stops · 4 if needed` (either half is omitted when zero). In HTML it links to the **Human Gates & Actions** table.

### Concrete Sample Outputs
Describe the result, not the intent. "The manifest lists the files" is not enough; show the manifest with real-looking field names and values. For a screen or diagram, say what appears, where, and what changes after each step.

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

### The four layers of an intent map
An intent map separates four kinds of content. Keep each one in its own place:

1. **Upfront decisions (`upfront_decisions[]`)** are answered *before* the map itself is approved: plan-level coordination, freeze or maintenance windows, fallback or identity policies, and scope boundaries.
2. **Stop-the-line gates and fallbacks (`human_steps[]`)** happen *during* execution: hard stops (`when: "before"`, such as explicit approval right before an irreversible transfer) and conditional escalations (`when: "if-needed"`, such as an elevated UI-only or sudo fallback).
3. **Demos (`actions[]`)** are strictly where *completed* work is demonstrated as done, classified `USER_FACING` or `SYSTEM`.
4. **Epic closure (`closure.check` + `closure.confirm`)** is the final check and the human sign-off for the whole epic.

**Rule:** never place a plan-level or pre-transfer coordination decision, such as agreeing a freeze window, as a Phase 1 stop-gate on a read-only demo. It must be answered before anyone approves the map, so it belongs in `upfront_decisions[]`.

**Rule:** a decision whose required input comes from a **prior demo's output** is not an upfront `D`-number decision. It is an in-line stop-the-line moment: record it in that demo's `human_steps[]` with `kind: "decision"` and `when: "before"` (or `"if-needed"` when it only arises conditionally). It renders on the flow line as a stop-gate, or as a dashed if-needed marker.

**Rule:** human actions that agents cannot perform because they lack access or permission, such as installing an app or completing an elevated console prompt, stay in-line stop-the-line moments (`human_steps[]`, `kind: "manual-action"`). A required human action with `when: "before"` always sits on the flow line as a stop-gate; an `if-needed` fallback sits below the card as a dashed conditional marker.

**Rule:** acceptance is the third kind of in-line human moment. A required acceptance pauses the flow at an `ACCEPTANCE` stop-gate until a person signs off. A skippable acceptance lets work continue, but its acknowledged risk stays visible in the tray and table.

### Human touchpoints: four different things
Keep these apart. Human involvement does not decide whether a demo is User-facing:

| Touchpoint | Where it goes | Effect on classification |
|---|---|---|
| A result people see or experience in normal use (for example "Recent receipts appear in the merchant portal") | `actions[]` with `user_facing: true` | Makes the demo `USER_FACING` |
| Work should **pause** until a person accepts a result | `human_steps[]` with `kind: "acceptance"` | None |
| Final sign-off on the **completed epic** | `closure.confirm` | None on demos |
| Approval to **start** work, or a human decision during execution | `human_steps[]` with `kind: "approval"` or `"decision"` | None |
| A plan-level decision that must be settled **before the map is approved** (freeze window, fallback identity policy, scope boundary) | `upfront_decisions[]` | None |
| Human **action** required where agents cannot act (elevated or UI-only step, missing permission scope, external system) | `human_steps[]` with `kind: "manual-action"` | None |

Do not add a trailing "show the stakeholder the results" action to the last demo: the final sign-off already lives in `closure.confirm`. `validate` warns (without failing) when an `actions[]` entry reads like a pre-work approval, coordination step, or decision, such as "get ... approval", "explicit approval", "agree ... before", or "ask ... to decide".

See `references/breakdown-rules.md` for good vs. bad demo examples.

---

## Step 3: Classify Each Demo (`USER_FACING` vs `SYSTEM`)

Ask one question about each action's demonstrated result: **would someone using the product normally see or experience this result?**

- **User-facing (`USER_FACING`)** — Yes. The result is something a person can see or experience in the normal course of using the product. Example: a new field shows up on a form. A machine can fully test and pass that check, but there is a screen people see during normal use, so it is User-facing.
- **System (`SYSTEM`)** — No. The result happens behind the scenes. Example: running a SQL query to confirm a schema change occurred. Nobody does that while normally using the product, so it is System.

| User-facing | System |
|---|---|
| A new field shows up on a form | A SQL query confirms a schema change occurred |
| A customer receives a refund confirmation email | An API returns the expected status and payload |
| An operator sees a new alert on the admin dashboard | A background job retries a failed task |
| A notification or spoken audio prompt plays for the user | Log inspection shows a record was written |
| A command-line tool that people normally use prints its report | A test suite passes with exit code 0 |

Rules:
- **Who counts as a user:** anyone who normally uses that product, including customers, operators, admins, and developers who use a developer tool.
- **What counts as experience:** screens, email, notifications, audio, video, and command-line tools whose normal users are people.
- **Proof-only output is System:** a diagnostic query, log inspection, or test output that exists only to prove the work is System.
- **Classify the result, not the checker.** Who or what runs the check does not matter. An automated test of a new form field is User-facing. A person running a SQL query is System.
- **Judgment words do not decide it.** Words like review, decide, or approver do not by themselves make a result User-facing.
- **Any part counts:** a demo is User-facing if any part of its demonstrated result is User-facing.
- **Tie-breaker:** if you are unsure whether people meet this result in normal use, name who would see it and where. If you can, it is User-facing; if you cannot, it is System.

**Neither label pauses work.** Both kinds can be fully tested and marked done by a machine. Being User-facing never pauses later work and never requires human approval. If a team wants work to pause for a person, record that as an explicit, separate `acceptance` step in `human_steps[]`. **Do not add acceptance gates just because a demo is User-facing.** Final epic closure (`closure`) is unchanged and keeps its original format (see `references/data-contract.md`).

Record the answer on every action with `user_facing` (and `user_sees` for User-facing results), then set the matching `execution`. Verify with:
```bash
python3 cli/map.py classify --file my-epic.json
python3 cli/map.py classify --summary "Assert the new field shows up on the form" --user-facing yes
```
Without `--user-facing`, `classify --summary` only guesses from the wording and warns you to state it explicitly.

**Older maps:** maps saved before v0.7.0 use `INTERACTIVE` / `DETERMINISTIC` with `driver`, `surfaces`, `intervention`, `human_eyes`, and `ambiguous`. They still load and show the new labels. When you revise one, restate each action with `user_facing`.

See `references/classification.md` for the full decision table.

---

## Step 4: Derive Slices, Post-Merge Slices, Edges & Front-Loaded Phases

> **A slice is independent from other slices — that is its defining character.**
>
> - Every `slice` lane starts in **Phase 1** and runs in parallel with all other slices, coordinated up front by the **Shared Contract** (agreed file schemas, API contracts, manifest fields, env vars) — NOT by waiting on another slice to finish.
> - Cross-slice edges (`slice-A -> slice-B`) and `merge -> slice` edges are **illegal** and rejected by `validate` as **hard errors**, as is any `slice` lane that starts after Phase 1. Allowed edges: `slice-X -> slice-X` (serial chain inside one slice), `slice-X -> merge-Y` (slices converging into the post-merge slice), and `merge-Y -> merge-Z`.
> - If you are tempted to draw a waterfall / Gantt-chart staircase from Slice 1 → Slice 2 → Slice 3 → Slice 4, **stop**: either those demos belong in one slice, or you need to define the Shared Contract so each slice can build and demo independently in Phase 1 against fixtures/stubs and then converge in a **post-merge slice**.
> - This rule is about Epic Map **slices**. Initiative Map **tracks** are different: cross-track dependencies between epics are valid there.

1. **Slices (Lanes) — Consolidation Rule:** A slice is a **parallel agent-team lane** (typically **2–5 slices** + 1 optional post-merge slice), NEVER 1-demo-per-story! When an epic has 10–15 stories, group sequential or tightly related stories into cohesive parallel slices so each slice represents a real team track — never create a 15-lane diagonal staircase.
2. **Post-Merge Slice:** When 2+ slices must join for end-to-end integration or release verification, add a lane with `kind: "merge"`, which is rendered and labelled as the next numbered slice (e.g. `SLICE 6`), with `span: [1, N]` and `span_label` in the data. While slices build independently against the Shared Contract, Merge cutover/integration demos MUST carry explicit dependency edges from every slice they integrate (orphan slices with no path to Merge are rejected by `validate`), and `span_label` must match actual incoming slice dependencies.
3. **Edges:** Connect prerequisite demos with `{ from, to, label, intent }`, where `intent` states the exact **behavioral boundary** (what the upstream demo proves or supplies that the downstream demo relies on).
4. **Shared Contract *(optional)*:** When multiple slices share a filename, schema, endpoint, or type name, list it in `shared_contract[]` (`name`, `kind`, `value_or_signature`, `owner_slice`, `consumers[]`, optional `notes`, `schema`, `schema_format`, `schema_url`).
   - `value_or_signature` is only the short summary in the table. Put the **full** contract in `schema`: a JSON object or array (such as JSON Schema) or text in any format (YAML, SQL, protobuf), up to 100,000 characters, with an optional `schema_format` label. Use `schema_url` (an `https://` URL or a safe relative path) to link to a schema that lives elsewhere. Both may be present.
   - **Never shorten a contract to fit the drawing.** The map drawing does not change; HTML shows the full schema in an expandable block under the row, and the standalone SVG prints it in full.
5. **Visual Axes & Per-Target Merge Points:** Every phase column is strictly 1 card wide (X = phase/time); parallel demos in the same `(lane, phase)` stack vertically (Y = parallelism). A feeding slice band extends horizontally to enclose every demo that belongs to that slice, including demos in Phase 2 or later (it does not stop at the end of Phase 1 when the slice continues). The post-merge band stays vertically centered on the feeding lanes. Lanes with `kind: "merge"` are rendered and labelled as the next numbered slice (e.g. `SLICE 6`); the merge points are the visual for merging.
   - **Direct edges:** A demo with exactly one incoming dependency gets one direct smooth cubic Bezier arrow.
   - **Merge lines:** A demo with **2+ incoming dependencies** gets its own small **merge point** (join dot) in the gutter about 26px left of that card, vertically centered on it. Each of that demo's dependency lines is a merge line: it exits straight east out of its source card when that horizontal run is clear, takes rounded elbows into a separated vertical channel in the local gutter just before that target's join dot, and curves into the dot. Channels are ordered so the lines stay parallel without bundling or crossing. Exactly one arrow then runs from the join dot to the card (e.g. if Demo X needs Demos 1, 2 and 4, lines from 1, 2 and 4 converge into one point, then one arrow goes to Demo X). This applies everywhere, including inside slices. There is no single full-height gate.
   - **Forward only:** Merge lines always move forward. They never run backward, left of their source card's right edge, including when a Phase 2 or later source card feeds a Phase 3 or later merge target.
   - **Separate exits:** Lines from the same source card stay separate, each with its own exit port and horizontal run.
   - **Obstacles:** A merge line never enters another *feeding* slice's band (only its own source slice), never crosses any card (including its own source card and intermediate cards inside a multi-phase post-merge lane), and never crosses the post-merge lane's label text. In a multi-phase post-merge lane, the join dot sits just left of its target card inside the lane rather than strictly on the outer lane perimeter; lines may travel through empty lane margin to reach it without touching cards or labels.
6. **Front-Loaded Phases (ASAP):** Every demo sits in `phase = 1` if it has no incoming edges, or `phase = 1 + max(dep.phase)` otherwise. Never leave idle gaps. Number demos `1..N` in strict phase order (`(phase, lane_index, id)`).

7. **Parallel Demos Must Prove Independence (v0.9.0):** Demos that share a lane and a phase are stacked in parallel in the same cell of that lane's row. A stack with no arrows silently claims those demos are independent, so each demo in a stack of 2 or more must either have a dependency arrow to another demo in the same stack or carry a one-line `independent_because` saying why it can be shown without the others finished. On a newly authored map (`"handoff": "v1"`) `validate` refuses the map when a stacked demo has neither. Maps without the marker only get a warning that names the demos.
   - If one demo needs another finished before it can be shown, add the dependency edge and run `derive`; the dependent demo moves to a later phase and the stack goes away.
   - A good reason explains why the result can be shown on its own, for example: `"Reads only the branch calendar fixture; the deadline demo writes nothing this demo reads."` It may mention shared files or possible merge conflicts, which are coordination concerns, not demo dependencies.
   - Rejected: empty or whitespace-only text, more than one line, more than 240 characters, placeholders such as `TBD`, `N/A`, `independent`, or `<reason>`, fewer than 15 characters or 3 words, and a copy of the demo's name or `demo_line`. A malformed reason is an error on every map.
   - Demos in the same phase but in different lanes are not a stack: slices stay independent of each other through the Shared Contract. A demo alone in its cell needs no reason; one may be recorded and is shown anyway.
   - Reviewers see the reason in the demo's detail tray under **Independent because**. Cards, layout, and routing do not change.

Compute phases and demo numbers automatically:
```bash
python3 cli/map.py derive my-epic.json --out my-epic.json
```

See `references/lanes-phases-initiatives.md` and `references/data-contract.md`.

---

## Step 5: Validate & Render Deterministic HTML / SVG

Always validate before rendering or presenting to a stakeholder:
```bash
python3 cli/map.py validate my-epic.json
python3 cli/map.py render my-epic.json --format html --theme default --out my-epic.html
```

Useful CLI flags:
- `--theme default` *(default)* | `paper` | `dark` | `/path/to/custom-theme.json`
- `--format html` *(interactive click-to-expand, zero external dependencies)* | `svg` *(byte-identical static vector)*
- `--no-pills` (hide User-facing/System badges and their legend)
- `--no-title` (embed cleanly inside another page)
- `python3 cli/map.py convert old-v1.yaml --out new-v3.json` (upgrades v1 YAML/JSON or v2 JSON to `epic-map-v3`)
- `python3 cli/map.py cold-read my-epic.json` (prints the cold-read prompt with the map; see Step 6b)
- `python3 cli/map.py check-theme default` (verifies theme tokens & WCAG ≥ 4.5 badge contrast)
- `python3 cli/map.py watch my-epic.json` (writes a live HTML map to a fixed path and re-renders it there whenever the map file changes; see "Live map for review" below)

On Initiative Maps, an `epic_map` link is valid only as an `https://` URL with a host or a safe relative path; `validate` rejects other schemes (`javascript:`, `data:`, `http:`, `file:`, ...), protocol-relative `//host` links, backslashes, and whitespace or control characters, and the HTML renderer shows an unsafe value as plain text instead of a link.

The rendered HTML embeds the raw map JSON unchanged in `<script id="map-data">`, so extracting that JSON and running `validate` on it succeeds. Derived per-demo `execution` and `execution_reasons` are embedded separately in `<script id="map-derived">`, which the demo tray uses.

### Live map for review (v0.10.0)

A normal `render` writes a frozen copy, so a reviewer has to open a new file after every revision. For review, use the optional live render instead:

```bash
python3 cli/map.py watch my-epic.json                 # writes my-epic-live.html next to the map and keeps watching
python3 cli/map.py watch my-epic.json --out review/live.html --interval 1 --reload 2
python3 cli/map.py watch my-epic.json --out review/live.html --once   # write the live page once and exit
```

- The live page is written to one fixed path (`--out`, default `<map name>-live.html` beside the map file). `watch` checks the map file every `--interval` seconds (default 1) and re-renders the same path when the file's modification time, size, or content changes. Writes are atomic, so the browser never reads a half-written page.
- If an edit leaves the map invalid, half-saved, or missing, `watch` keeps the last good page and reports the problem, then picks up the next valid change.
- Open the printed `file://` URL once in the browser and leave it open. The page reloads itself every `--reload` seconds (default 2, range 0.5 to 3600). This works from a `file://` URL in Chrome and Safari, where reading local files with fetch or XHR is usually blocked.
- Before each reload the page saves the window scroll position, the scroll position of the map frame, the detail tray and the tables, and the open demo tray and selected demo in `sessionStorage`. The next load restores them, so the reviewer stays where they were.
- The live page is the normal HTML render plus one small script before `</body>`. Normal `render` output is unchanged and byte-identical to earlier versions. Stop watching with Ctrl+C.
- `--theme`, `--no-pills`, and `--no-title` work as they do for `render`.

See `references/visual-spec.md` for visual standards and theme tokens.

---

## Step 6: Revision Loop (mandatory)

A first render is a **draft for discussion**, never the final map. Iterative human revision is a required part of this skill:

1. **Present & invite targeted feedback.** Show the rendered HTML (and the JSON) to the human stakeholder and explicitly ask for targeted feedback, for example:
   - Should any slice be **split** or **merged**?
   - Should any demo's **classification** (User-facing / System) change?
   - Are the **dependencies / edges** right (missing, wrong direction, wrong intent)?
   - Should any **value statement**, walkthrough, sample output or acceptance criteria be reworded?
   - Are the **shared contract** entries correct and complete?
   - Are any **defined terms** or **edge cases** missing or wrong?
   - Are **human gates & actions** (approvals, decisions, manual steps) recorded in `human_steps[]` rather than inside demo `actions[]`?
   - Are **upfront decisions** that must be answered before the map is approved (freeze windows, fallback identity policies, scope boundaries) recorded in `upfront_decisions[]` rather than as a Phase 1 stop-gate?
2. **Patch only what changed.** Apply the feedback to the existing JSON, editing ONLY the affected slices, demos, edges, contracts or text. Preserve every untouched slice, demo and ID exactly as it was (do not renumber or rename stable `id`s).
3. **Re-derive when dependencies change.** If edges, lanes or demo placement changed, run
   ```bash
   python3 cli/map.py derive my-epic.json --out my-epic.json
   ```
   so front-loaded phases and phase-ordered demo numbers stay accurate.
4. **Bump the revision.** Increment the top-level `version` by 1. If `approval.state` was `approved`, reset it to `proposed` — any plan change reopens review. Recording or clearing demo completion (`demos[].completed`) is progress, not a plan change: do **not** bump `version` and do **not** reset `approval.state` for it. Folding cold-read resolutions into the same draft (Step 6b) does not bump `version` either. Bumping `version` makes an earlier `cold_read` stale.
5. **Re-validate and re-render.**
   ```bash
   python3 cli/map.py validate my-epic.json
   python3 cli/map.py render my-epic.json --format html --theme default --out my-epic.html
   ```
   Fix every validation error before showing the map again.
6. **Repeat** steps 1–5 until the human explicitly approves the map. Summarize what changed in each revision (which slices/demos/edges/contracts) so the stakeholder can review just the delta.

See `references/breakdown-rules.md` for the revision checklist.

---

## Step 6b: Cold-Read Check Before Approval (mandatory on new maps)

Before a new map is approved, have a **fresh agent with no other context** read **only the map** and list everything it would have to guess about the **end result**, with the demo or section where each guess arises. Implementation choices the builder is free to make are not guesses.

1. Print the ready-to-use prompt with the map and give only that to the reader:
   ```bash
   python3 cli/map.py cold-read my-epic.json > cold-read-prompt.md
   ```
   If no second agent is available, use a separate fresh session with no prior context (`--mode fresh_session`). If even that is truly impossible, record it honestly with `python3 cli/map.py cold-read my-epic.json --unavailable "<reason>"`. Never fake a fresh read.
2. Record the reader's list. This stamps `cold_read.map_version` with the current `version`:
   ```bash
   python3 cli/map.py cold-read my-epic.json --record guesses.json --reader "Fresh reviewer agent"
   ```
3. Resolve every guess in the same draft, without bumping `version`:
   - **Mechanical gaps** (the answer is known): write it into the map and record `resolution`.
   - **Gaps that need the stakeholder's judgment:** add an `upfront_decisions[]` entry and set `resolution_kind: "decision"` with `decision`.
   - **Left to the builder:** set `resolution_kind: "left_to_builder"` and give the reason in `resolution`.
   ```bash
   python3 cli/map.py cold-read my-epic.json --resolve 1 --resolution "Added an edge case for closed days."
   ```
4. A later revision bumps `version`, which makes the cold read stale. Run a new one before approval.

On a marked map, `validate` fails an `approved` map whose `cold_read` is missing, stale, or has an unresolved guess, and lists the unresolved guesses. While `proposed`, these are warnings. The **Cold-read check** table renders at the end of the review material below the map. See `references/cold-read.md`.

---

## Step 7 — Track Progress on an Approved Map

Once an Epic Map is approved (`approval.state: "approved"`), it doubles as a visual progress tracker showing what is done, what is being worked on, what is left, and what is blocked and on whom:

- **Four states per demo:**
  - **Completed:** `demos[].completed: true` (the only way to mark a demo done).
  - **In progress:** `demos[].progress: { "state": "in_progress", "since"?: "<ISO 8601 date or date-time>" }`.
  - **Waiting:** `demos[].progress: { "state": "waiting", "waiting_on": "<person, role, or team>", "reason": "<one short sentence>", "since"?: "<ISO 8601 date or date-time>" }`. Waiting on another demo is **not** `waiting` (dependency arrows already show that); use `waiting` only when someone or something outside the map must act. `waiting` is distinct from `human_steps[]` (planned gates vs. what is stuck right now).
  - **Not started:** neither `completed: true` nor `progress`.
  - A demo cannot have both `completed: true` and `progress` (validation error).
- **Optional sign-off (`demos[].sign_off`):**
  - Stored alongside `completed: true`: `{ "by": "...", "on_behalf_of"?: "...", "at": "<ISO 8601 date or date-time>", "note"?: "<what was seen>" }`.
  - `sign_off` is optional for every demo, User-facing or System. It records who looked at the result (directly or by proxy, including an agent delegate) and what was observed. It can be recorded when the demo is completed or later, without clearing completion. A completed demo without `sign_off` produces no warning, while `sign_off` without `completed: true` is an error.
- **CLI commands:**
  ```bash
  # Mark any demo done (clears any progress; sign-off optional)
  python3 cli/map.py complete my-map.json --demo d1

  # Optionally record sign-off, now or after the demo is already done (--at defaults to today UTC)
  python3 cli/map.py complete my-map.json --demo 2 --signed-off-by "Maya Chen" --on-behalf-of "the stakeholder team" --note "Verified in staging"

  # Clear completion (also removes sign_off)
  python3 cli/map.py complete my-map.json --demo d1 --clear

  # Set live progress on an approved map
  python3 cli/map.py progress my-map.json --demo d3 --state in_progress --since 2026-12-26
  python3 cli/map.py progress my-map.json --demo 4 --state waiting --on "Finance operations" --reason "Confirm the daily refund cap" --since 2026-12-19

  # Clear live progress (always allowed, even on unapproved maps)
  python3 cli/map.py progress my-map.json --demo d3 --clear
  ```
  `complete` automatically removes `progress` from demos it marks done, and rejects `--note` when multiple `--demo` flags are passed. `progress` refuses to set state on a completed demo (clear completion first) or on an unapproved map.
- **Progress, not a plan change:** recording or clearing `completed`, `progress`, or `sign_off` never changes `version` and never resets `approval.state`. `derive`, `convert`, and HTML round-trip all preserve them.
- **Approved maps only:** badges and the Waiting list are drawn only when `approval.state` is `"approved"`. On any other map, `validate` emits a warning, draws nothing, and preserves the data so badges reappear if the map is approved again.
- **What is drawn (HTML and standalone SVG):**
  - Each card carries at most one 18px badge in the bottom-right corner (a crowded card reserves this corner and shows the `D`-number tags that fit plus `+N`): **completed** = green check, **in progress** = blue half-filled circle, **waiting** = purple hourglass (distinct from amber stop-gates and dashed if-needed markers), **not started** = no badge.
  - Header count omits zeros, e.g. `9/18 demos done · 3 in progress · 2 waiting` (or `3/8 demos done` when only completions are recorded).
  - Below **Intent** and above **Decisions**, a **Waiting** table lists Demo, Waiting on, Reason, and Since (longest waiting first, entries without `since` last; omitted when nothing is waiting). In HTML, clicking a Waiting row jumps to that demo card, and clicking the header's waiting count jumps to the Waiting list.
  - The HTML detail tray shows the progress state (with waiting on, reason, and fixed date `since`) and `sign_off` summary when present. Dates are always rendered as fixed dates, never relative phrases like "3 days ago".
- **Integrating external tools:** dashboards, portals, or CI scripts should update progress either by writing `completed`, `progress`, and `sign_off` directly into the `epic-map-v3` JSON (and running `cli/map.py validate`) or by invoking `cli/map.py complete` / `cli/map.py progress`, then re-rendering HTML/SVG with `cli/map.py render`.
- **No side effects & compatibility:** progress never changes `USER_FACING` / `SYSTEM` classification, card geometry, layout, or edge routing.
