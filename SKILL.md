---
name: intent-map
description: Turn a PRD or conversation into a validated, visual Epic Map (or Initiative Map for 2+ epics) with dependency-bounded Slices, front-loaded Phases, strict DETERMINISTIC vs INTERACTIVE demo classification, and deterministic self-contained HTML/SVG rendering.
---

# Intent Map Skill

**Intent Map** (skill slug `intent-map`, canonical repo `BeerCanLabs/intent-map`) turns intended outcomes into maps. An Intent Map represents one of two map types:
- an **Epic Map** (`epic-map-v3`) for a single epic, or
- an **Initiative Map** (`initiative-map-v1`) for work spanning 2+ epics.

The map-type names `epic-map` and `initiative-map` stay unchanged, and legacy `epic-map` v1 YAML, v2 JSON, and the GitHub issue labels `epic-map:proposed` / `epic-map:approved` remain fully supported.

Turn a PRD, design doc, or freeform verbal/text conversation into a clear, stakeholder-ready **Epic Map** (or **Initiative Map** when work spans 2+ epics) that shows:
- **What** a real user or stakeholder can watch working at each step (**Demonstrations**)
- **Which** tracks can be built in parallel by independent agent teams (**Slices** + **Merge** rows)
- **When** each demo lands (**Phases**, computed by front-loaded ASAP longest-chain scheduling)
- **How** each demo is verified (**DETERMINISTIC** vs **INTERACTIVE**)

This skill is **100% portable** across Claude, Gemini, Grok, and Cursor. All validation, derivation, conversion, and rendering run locally via Python 3 standard library only (`python3 cli/map.py ...`, zero external dependencies).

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
2. **Demonstrations:** list watchable demos (Step 2), each with a value statement.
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

---

## Step 2: Break Work into Demonstrations

Every card on an Epic Map is a **Demonstration** — something a stakeholder can actually watch run or click through, NOT an internal task or code layer.

For every Demo, write:
- `title`: Short, scannable title (ideally 3–6 words)
- `value_statement`: Plain-language reason this demo matters to the user/client
- `demo_line`: One-sentence summary of the demo
- `observable`: Concrete walkthrough of **what you should expect from this demo**. For `INTERACTIVE` demos, explicitly name the **human action** and the **screen / UI surface**.
- `sample_output` *(optional, strongly recommended)*: Concrete CLI output, API payload, or step-by-step UI state transcript shown in the detail panel
- `acceptance_criteria` *(optional)*: Short bulleted list of pass/fail conditions
- `stories[]` *(optional)*: Story or issue refs — accepts `#123`, `PROJ-12`, or unfiled/local story IDs like `S1`, `S1.1`, `S12`, `US-4`.
- `actions[]`: Ordered list of action objects matching `schemas/epic-map-v3.schema.json` (all 6 fields required):
  ```json
  {
    "id": "d1-a1",
    "summary": "Concrete action description (at least 10 characters)",
    "driver": "harness-driven",
    "execution": "DETERMINISTIC",
    "surfaces": ["api"],
    "intervention": "none"
  }
  ```
  - `driver`: `"harness-driven"` | `"human-driven"`
  - `execution`: `"DETERMINISTIC"` | `"INTERACTIVE"` (must match `core/classify.py`)
  - `surfaces`: non-empty list from `["api", "config", "ui", "display", "badge", "console", "message"]`
  - `intervention`: `"none"` | `"person"` (optional booleans: `ambiguous`, `human_eyes`)

See `references/breakdown-rules.md` for good vs. bad demo examples.

---

## Step 3: Classify Execution (`DETERMINISTIC` vs `INTERACTIVE`)

Every Demo is classified strictly from its `actions[]` (`driver`, `surfaces`, `intervention`, `summary`, and optional `ambiguous` / `human_eyes`):
- **`DETERMINISTIC`** — Every action is machine-verifiable without human eyes: CLI command, exit code, HTTP/API status & JSON payload, schema check, DB/file assertion, automated test suite.
- **`INTERACTIVE`** — *Any* action involves a browser/UI screen, clicking, typing, visual layout, audio/video, human judgment, or live human-in-the-loop sign-off.
- **Gray-area tie-breaker:** Whenever an action is ambiguous or could require human eyes, classify it as **`INTERACTIVE`**.

Verify your classification with:
```bash
python3 cli/map.py classify --file my-epic.json
```

See `references/classification.md` for the full decision table.

---

## Step 4: Derive Slices, Merge Rows, Edges & Front-Loaded Phases

> **A slice is independent from other slices — that is its defining character.**
>
> - Every `slice` lane starts in **Phase 1** and runs in parallel with all other slices, coordinated up front by the **Shared Contract** (agreed file schemas, API contracts, manifest fields, env vars) — NOT by waiting on another slice to finish.
> - Cross-slice edges (`slice-A -> slice-B`) and `merge -> slice` edges are **illegal** and rejected by `validate` as **hard errors**, as is any `slice` lane that starts after Phase 1. Allowed edges: `slice-X -> slice-X` (serial chain inside one slice), `slice-X -> merge-Y` (slices converging into a Merge row), and `merge-Y -> merge-Z`.
> - If you are tempted to draw a waterfall / Gantt-chart staircase from Slice 1 → Slice 2 → Slice 3 → Slice 4, **stop**: either those demos belong in one slice, or you need to define the Shared Contract so each slice can build and demo independently in Phase 1 against fixtures/stubs and then converge at a **Merge** row.
> - This rule is about Epic Map **slices**. Initiative Map **tracks** are different: cross-track dependencies between epics are valid there.

1. **Slices (Lanes) — Consolidation Rule:** A slice is a **parallel agent-team lane** (typically **2–5 slices** + 1 optional Merge row), NEVER 1-demo-per-story! When an epic has 10–15 stories, group sequential or tightly related stories into cohesive parallel slices so each slice represents a real team track — never create a 15-lane diagonal staircase.
2. **Merge Rows:** When 2+ slices must join for end-to-end integration or release verification, add a `merge` lane with `span: [1, N]` (wait bar across earlier phases) and `span_label`. While slices build independently against the Shared Contract, Merge cutover/integration demos MUST carry explicit dependency edges from every slice they integrate (orphan slices with no path to Merge are rejected by `validate`), and `span_label` must match actual incoming slice dependencies.
3. **Edges:** Connect prerequisite demos with `{ from, to, label, intent }`, where `intent` states the exact **behavioral boundary** (what the upstream demo proves or supplies that the downstream demo relies on).
4. **Shared Contract *(optional)*:** When multiple slices share a filename, schema, endpoint, or type name, list it in `shared_contract[]` (`name`, `kind`, `value_or_signature`, `owner_slice`, `consumers[]`, optional `notes`).
5. **Visual Axes & Per-Target Merge Points:** Every phase column is strictly 1 card wide (X = phase/time); parallel demos in the same `(lane, phase)` stack vertically (Y = parallelism). Feeding slice bands end before the phase where post-merge work begins, and the post-merge band stays vertically centered on the feeding lanes. A demo with exactly one incoming dependency gets one direct curved arrow. A demo with **2+ incoming dependencies** gets its own small **merge point** (join dot) in the gutter just left of that card: each of that demo's dependency lines curves into that single point, and exactly one arrow runs from the join point to the card (e.g. if Demo X needs Demos 1, 2 and 4, lines from 1, 2 and 4 converge into one point, then one arrow goes to Demo X). This applies everywhere, including inside slices. There is no single full-height gate. Lanes with `kind: "merge"` are drawn and labelled as regular slices continuing the numbering (e.g. `SLICE 4`); the merge points are the visual for merging.
6. **Front-Loaded Phases (ASAP):** Every demo sits in `phase = 1` if it has no incoming edges, or `phase = 1 + max(dep.phase)` otherwise. Never leave idle gaps. Number demos `1..N` in strict phase order (`(phase, lane_index, id)`).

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
- `--no-pills` (hide `INTERACTIVE`/`DETERMINISTIC` badges)
- `--no-title` (embed cleanly inside another page)
- `python3 cli/map.py convert old-v1.yaml --out new-v3.json` (upgrades v1 YAML/JSON or v2 JSON to `epic-map-v3`)
- `python3 cli/map.py check-theme default` (verifies theme tokens & WCAG ≥ 4.5 badge contrast)

See `references/visual-spec.md` for visual standards and theme tokens.

---

## Step 6: Revision Loop (mandatory)

A first render is a **draft for discussion**, never the final map. Iterative human revision is a required part of this skill:

1. **Present & invite targeted feedback.** Show the rendered HTML (and the JSON) to the human stakeholder and explicitly ask for targeted feedback, for example:
   - Should any slice be **split** or **merged**?
   - Should any demo's **classification** (DETERMINISTIC / INTERACTIVE) change?
   - Are the **dependencies / edges** right (missing, wrong direction, wrong intent)?
   - Should any **value statement**, walkthrough, sample output or acceptance criteria be reworded?
   - Are the **shared contract** entries correct and complete?
2. **Patch only what changed.** Apply the feedback to the existing JSON, editing ONLY the affected slices, demos, edges, contracts or text. Preserve every untouched slice, demo and ID exactly as it was (do not renumber or rename stable `id`s).
3. **Re-derive when dependencies change.** If edges, lanes or demo placement changed, run
   ```bash
   python3 cli/map.py derive my-epic.json --out my-epic.json
   ```
   so front-loaded phases and phase-ordered demo numbers stay accurate.
4. **Bump the revision.** Increment the top-level `version` by 1. If `approval.state` was `approved`, reset it to `proposed` — any change reopens review.
5. **Re-validate and re-render.**
   ```bash
   python3 cli/map.py validate my-epic.json
   python3 cli/map.py render my-epic.json --format html --theme default --out my-epic.html
   ```
   Fix every validation error before showing the map again.
6. **Repeat** steps 1–5 until the human explicitly approves the map. Summarize what changed in each revision (which slices/demos/edges/contracts) so the stakeholder can review just the delta.

See `references/breakdown-rules.md` for the revision checklist.
