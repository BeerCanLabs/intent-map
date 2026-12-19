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
- `actions[]`: Concrete list of `{ kind, text }` steps (`do`, `see`, `assert`, `command`)
- Optional but strongly recommended: `sample_output` (verbatim CLI output, API JSON, or UI state walkthrough) and `acceptance_criteria[]`.

## 4. Behavioral Edges & Shared Contracts
- Every edge has `label` (short noun phrase) and `intent` (why the downstream demo depends on the upstream demo's behavior).
- When two parallel slices share a filename, JSON schema, route, or symbol name, record it in `shared_contract[]` with `owner_slice` and `consumers[]`.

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
