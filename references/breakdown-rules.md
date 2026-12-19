# Breakdown Rules: Outcome → Demonstrations

## 1. Client-Facing Outcome
Every Epic Map starts with a single `outcome` sentence describing the observable capability delivered to a real user, adopter, or operator.

**Good:**
> "An adopting team installs the SDLC packages, registers their own product team and role authority in the Product Portal, and packs clean skills with zero vendor or personal hardcoding."

**Bad (rejected by validator):**
> "Refactor repository layout and wire up portal authority hooks."

## 2. Demonstrations, Not Tasks
Each node on an Epic Map is a **Demonstration** — an observable proof that a slice of value works.

| Internal Task (Avoid) | Demonstration (Use) |
|---|---|
| "Add SQL migration for roles table" | "Register team and route authority" |
| "Write allowlist parser" | "Define the ship boundary" |
| "Update unit tests" | "Neutralize test fixtures & pass full suite" |

## 3. Required Demo Fields
- `title`: 3–6 words, scannable on a card
- `value_statement`: Why this demo matters to the user/adopter
- `demo_line`: One-sentence summary
- `observable`: Step-by-step description of **what you see when you watch this demo**. For `INTERACTIVE` demos, explicitly name the **human action** (click, type, open) and the **screen/UI surface**.
- `actions[]`: Concrete list of 6-field action objects: `{ id, summary, driver, execution, surfaces, intervention }` (`driver`: `harness-driven` | `human-driven`; `execution`: `DETERMINISTIC` | `INTERACTIVE`; `surfaces`: subset of `api`, `config`, `ui`, `console`, `badge`, `message`, `display`; `intervention`: `none` | `person`; optional `ambiguous`, `human_eyes`).
- Optional but strongly recommended: `sample_output` (verbatim CLI output, API JSON, or UI state walkthrough) and `acceptance_criteria[]`.

## 4. Behavioral Edges & Shared Contracts
- Every edge has `label` (short noun phrase) and `intent` (why the downstream demo depends on the upstream demo's behavior).
- When two parallel slices share a filename, JSON schema, route, or symbol name, record it in `shared_contract[]` with `owner_slice` and `consumers[]`.

## 4b. Slice Consolidation Rules (2–5 Parallel Slices, Never 1-Demo-Per-Story)
- A **Slice** is an independent **parallel agent-team lane**, not a wrapper around a single story.
- Target **2–5 parallel `slice` lanes** plus **1 optional `merge` row** where slices converge.
- When an epic has **10–15 stories**, group sequential or tightly coupled stories into the same slice across Phases 1..N (e.g., Slice 1: Auth & Core API, Slice 2: CLI & Release Bundle, Slice 3: CDN & Hosting, Merge 1: Cutover & Verification).
- **Anti-pattern:** Creating 12–15 lanes with 1 demo each produces a giant diagonal staircase with no real parallel team boundaries. `core/validate.py` emits a warning when an Epic Map has >6 slices or mostly 1-demo slices.

## 4c. Slice Independence (Hard Validation Rule)
- **A slice is independent from other slices — that is its defining character.**
- Every `slice` lane starts in **Phase 1** and runs in parallel with all other slices, coordinated up front by the **Shared Contract** (agreed file schemas, API contracts, manifest fields, env vars) — NOT by waiting on another slice to finish.
- Cross-slice edges (`slice-A -> slice-B`) and `merge -> slice` edges are **illegal**; `core/validate.py` rejects them as **hard errors**, and also rejects any `slice` lane whose first demo is in Phase > 1.
- Allowed edges: `slice-X -> slice-X` (serial chain within one independent slice), `slice-X -> merge-Y` (slices converging into a Merge row), `merge-Y -> merge-Z`.
- If you are tempted to draw a waterfall / Gantt-chart staircase (Slice 1 in Phase 1 → Slice 2 in Phase 2 → Slice 3 in Phase 3 …), **stop**: either those demos belong in one slice, or define the Shared Contract so each slice can build and demo independently in Phase 1 against fixtures/stubs, then converge at a **Merge** row.
- Consolidating slices must never turn independent slices into a sequence: 2–5 consolidated slices still each start in Phase 1.
- **Merge integration rule:** While parallel slices build independently against the Shared Contract, Merge cutover/verification demos MUST carry explicit dependency edges from every slice they integrate (an orphan slice with no path to Merge is a hard validation error), and `span_label` must accurately match the actual incoming slice dependencies.

## 5. Revision Loop Checklist (mandatory)
Present every rendered map to the human stakeholder and invite targeted feedback. For each round of feedback:
- [ ] Patch ONLY the affected slices, demos, edges, shared-contract entries or text in the existing JSON; keep untouched slices and all stable `id`s unchanged.
- [ ] If dependencies changed, re-run `python3 cli/map.py derive <file> --out <file>`.
- [ ] Bump top-level `version` by 1; if `approval.state` was `approved`, set it back to `proposed`.
- [ ] Re-run `python3 cli/map.py validate <file>` (0 errors) and re-render HTML/SVG.
- [ ] Tell the stakeholder exactly what changed, then repeat until they approve.

Typical feedback and the minimal patch:
| Feedback | Patch only |
|---|---|
| "Split Slice 2" / "Merge slices 2 and 3" | The affected `lanes` and the `lane_id` of their demos; edges only if dependencies change |
| "Demo 4 should be Interactive" | That demo's `actions[]` driver/surfaces (classification is derived from actions) |
| "Demo 5 also needs Demo 3" | Add/adjust that one edge (`label` + `intent`), then derive |
| "Reword the value statement" | That demo's `value_statement` |
| "Add the shared tier key" | One `shared_contract[]` entry |
