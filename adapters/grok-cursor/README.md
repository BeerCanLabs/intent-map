# Grok & Cursor Adapter

Requires Python 3.10 or newer.

Unpack the **Intent Map** package `intent-map.tar.gz` (from `BeerCanLabs/intent-map`) into `.cursor/skills/intent-map/` (per-repo) or `~/.cursor/skills/intent-map/` (global):
```bash
mkdir -p ~/.cursor/skills/intent-map
tar -xzf intent-map.tar.gz -C ~/.cursor/skills/intent-map --strip-components=1
```

Both Cursor and Grok automatically detect `SKILL.md` via its YAML frontmatter (`name: intent-map`) and run `python3 cli/map.py validate` and `render` with zero external dependencies.

Classify each demo action with `user_facing`: `true` (User-facing) when someone using the product normally would see or experience the result, otherwise `false` (System). Neither label pauses work or requires human approval.

Mark every new Epic Map with `"handoff": "v1"`, give each demo a concrete `sample_output`, and run the cold-read check (`references/cold-read.md`) before approval.
