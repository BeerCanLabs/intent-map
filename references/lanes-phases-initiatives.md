# Lanes, Front-Loaded Phases & Initiatives

## 1. Slices & Merge Lanes
- **Slice (`kind: "slice"`):** A dependency-bounded vertical lane that an independent agent team can build in parallel with other slices.
- **Merge (`kind: "merge"`):** A convergence lane that waits for 2+ slices to complete before running integration or release verification.
  - Set `span: [1, k]` where `k` is the last phase before the merge demo lands, and `span_label` (e.g. `"Wait for Slice 1 & Slice 2 to finish"`).

## 2. Front-Loaded (ASAP) Phase Scheduling
Phases are computed deterministically from the dependency graph (`core/derive.py`):
- A demo with **no incoming edges** has `phase = 1`.
- Otherwise, `phase = 1 + max(dep.phase for dep in incoming_edges)`.
- No cycles are allowed (DAG).
- Demos are numbered `1..N` in strict phase order: sorted by `(phase, lane_index, id)`.
- If a `(lane, phase)` cell contains 2 demos (such as two demos in the same slice and phase), the renderer places them side-by-side cleanly within that phase column.

## 3. Epic Map vs. Initiative Map
| Aspect | Epic Map (`epic-map-v3`) | Initiative Map (`initiative-map-v1`) |
|---|---|---|
| Scope | 1 epic, 1 client-facing outcome | 2+ epics sharing a broader initiative |
| Rows | `lanes` (`slice` + `merge`) | `tracks` (parallel capability tracks) |
| Columns | `Phase 1..N` | `Layer 1..N` |
| Cards | Demonstrations (`Demo N`) | Epics (`Epic #N`) with optional `approval_state` |
| Approval gate | Yes (a human approves the epic map) | **No** (`approval.required: false` — informational only) |
