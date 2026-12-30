# Demo Classification: User-facing vs System

Every demo is classified from its `actions[]` by `core/classify.py` (`classify_action` and `demo_execution`).

## The Deciding Question
**Would someone using the product normally see or experience this result?**

- **User-facing (`USER_FACING`):** yes. The demonstrated result is something a person can see or experience in the normal course of using the product.
- **System (`SYSTEM`):** no. The demonstrated result happens behind the scenes.

The canonical pair:
- **System:** run a SQL query to confirm a schema change occurred. That is not a normal action for someone using the product.
- **User-facing:** a new field shows up on a form. A machine can fully read, test, and pass this check, but people see that screen during normal use of the product.

## More Examples
| Result | Classification | Why |
|---|---|---|
| A new field shows up on a form | User-facing | People filling in the form see it |
| A customer receives an order confirmation email | User-facing | Email is part of the experience |
| A push notification tells the user a payment arrived | User-facing | Notifications reach people in normal use |
| A voice assistant speaks a new confirmation | User-facing | Audio is experienced |
| An operator sees a queue-depth chart on the admin dashboard | User-facing | Operators and admins are users |
| A command-line tool that developers normally run prints a new summary | User-facing | The tool's normal users are people |
| A SQL query confirms a schema change occurred | System | Diagnostic proof only |
| An internal API returns HTTP 200 with the expected payload | System | Consumed by other software |
| A nightly job archives old records | System | Runs behind the scenes |
| Log inspection shows the cache was invalidated | System | Proof-only inspection |
| An automated test suite passes with exit code 0 | System | Test output exists only to prove the work |

## Rules
1. **User** means anyone who normally uses the product: customers, operators, admins, support staff, or developers using a developer product.
2. **Experience** includes screens, email, notifications, audio, video, and command-line tools whose normal users are people.
3. A diagnostic query, log inspection, or test output that exists only to prove the work is **System**.
4. Classify **what the result shows**, not who drives the check. A harness-driven check of a new form field is User-facing. A person running a database query is System.
5. Judgment words such as review, decide, or approver do not by themselves make a result User-facing.
6. A demo is User-facing if **any part** of its demonstrated result is User-facing.
7. If unsure, name who would see the result and where during normal use. If you can name both, it is User-facing; otherwise it is System.

Both kinds need a concrete `sample_output` on new maps: a screen walkthrough or message for User-facing results, and example data, a record, or check output for System results.

## Neither Label Pauses Work
Both kinds can be fully tested and marked done by a machine. Being User-facing never pauses later work and never requires human approval. `sign_off` is optional for both.

If a team wants work to pause for a person, add an explicit, separate `acceptance` step to `human_steps[]`. Do not add acceptance gates just because a demo is User-facing. Final epic closure (`closure`) is unchanged.

## Action Schema (`schemas/epic-map-v3.schema.json`)
```json
{
  "id": "d1-a1",
  "summary": "Assert the new shipping-notes field is present on the checkout form",
  "user_facing": true,
  "user_sees": "A new Shipping notes field on the checkout form",
  "execution": "USER_FACING"
}
```

```json
{
  "id": "d2-a1",
  "summary": "Run a SQL query to confirm the new column exists",
  "user_facing": false,
  "execution": "SYSTEM"
}
```

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Slug unique within the demo |
| `summary` | yes | The check that demonstrates the result (10–300 characters) |
| `user_facing` | yes | `true` if someone using the product normally would see or experience this result |
| `user_sees` | no | What a person can see or experience (5–300 characters); only with `user_facing: true` |
| `execution` | yes | `USER_FACING` when `user_facing` is `true`, otherwise `SYSTEM` |

## Rules Enforced by `core/classify.py`
- `classify_action`: the `user_facing` boolean decides. `driver`, `intervention`, `human_eyes`, `ambiguous`, and `surfaces` never override it.
- `demo_execution`: `USER_FACING` when any action is `USER_FACING`, otherwise `SYSTEM`.
- `validate` rejects an `execution` that does not match, a missing `user_facing`, and `user_sees` on a System action.
- `validate` warns, without failing, when an action marked `user_facing: false` describes something on a screen or sent to a person.
- `classify --summary "..." --user-facing yes|no` classifies one action. Without `--user-facing` it guesses from the wording and warns that the guess should be confirmed.

## Older Maps (before v0.7.0)
Maps saved before v0.7.0 used `INTERACTIVE` and `DETERMINISTIC` with the action fields `driver`, `surfaces`, `intervention`, `ambiguous`, and `human_eyes`.
- Those actions still validate, convert, derive, and render. Each keeps the classification it was saved with and is shown with the new label: `INTERACTIVE` as User-facing and `DETERMINISTIC` as System.
- `INTERACTIVE` and `DETERMINISTIC` are accepted as aliases of `USER_FACING` and `SYSTEM`.
- Themes that use the `INTERACTIVE` and `DETERMINISTIC` badge keys still load.
- `epic-map-v1` and `epic-map-v2` conversion still works.
- When revising an older map, restate each action with `user_facing`. Once `user_facing` is present, the legacy fields are ignored.

## What Counts as a Demo Action
A demo is **not** where work is done; it is where completed work is **demonstrated as done**. Classify only the checks that prove the finished outcome:
- A result people see in normal use is an `actions[]` entry with `user_facing: true`.
- The final sign-off on the completed epic is `closure.confirm`, not a trailing action on the last demo.
- An approval to start work, or a human decision or coordination step, goes in `human_steps[]` (`kind: "approval"` or `"decision"`).
- A planned pause for a person to accept a result goes in `human_steps[]` (`kind: "acceptance"`).
- A plan-level decision that must be answered before the map itself is approved, such as agreeing a freeze window, a fallback identity policy, or a scope boundary, goes in the root-level `upfront_decisions[]`, not in a demo's `human_steps[]`.
- A human action an agent cannot perform (elevated or UI-only confirmation, missing permission scope, external system step) goes in `human_steps[]` (`kind: "manual-action"`).

`demo_execution` reads `actions[]` only, so `human_steps[]` never changes a demo's classification. `validate` emits a non-blocking warning when an `actions[]` summary reads like a pre-work approval, coordination step, or decision (for example "get ... approval", "explicit approval", "agree ... before", "ask ... to decide").
