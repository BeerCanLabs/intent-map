# Execution Classification: DETERMINISTIC vs INTERACTIVE

Every Demo is classified strictly from its `actions[]` and `observable` text.

## Rules
1. **Action-level classification (`core/classify.py`):**
   - **`INTERACTIVE`** if the action:
     - Uses `kind: "see"` (requires human eyes), **or**
     - Mentions any UI/human surface (`browser`, `click`, `screen`, `page`, `UI`, `modal`, `button`, `form`, `visual`, `human`, `layout`, `screenshot`, `audio`, `video`, `portal`, `sign-off`, `watch`, `drag`, `hover`, etc.).
   - **`DETERMINISTIC`** only if the action is explicitly machine-verifiable (`command`, `CLI`, `exit code`, `HTTP 200`, `JSON`, `schema`, `pytest`, `npm test`, `grep`, `rg`, `SQL`, `tarball`, `allowlist`, `diff`, `assert`, etc.) AND contains no interactive cues.
   - **Gray-area tie-breaker:** If an action matches neither clearly (or matches both), it defaults to **`INTERACTIVE`**.

2. **Demo-level rollup (`demo_execution`):**
   - If **any** action in `actions[]` is `INTERACTIVE` → the entire Demo is **`INTERACTIVE`**.
   - Only when **every** action is `DETERMINISTIC` (and `observable` has no interactive UI cues) → the Demo is **`DETERMINISTIC`**.

## Examples
- Running `npm run check:ship-boundary` and checking exit code 0 → **`DETERMINISTIC`**
- Opening the Product Portal Team Roster page, registering roles, and verifying the Approve button is blocked for non-Tech-Lead users → **`INTERACTIVE`**
- Running `rg` across 26 files and running `npm test && pytest` → **`DETERMINISTIC`**
