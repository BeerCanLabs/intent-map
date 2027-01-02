# Gemini CLI Adapter

Requires Python 3.10 or newer.

Unpack the **Intent Map** package `intent-map.tar.gz` into your Gemini extensions/skills folder (or any project directory):
```bash
mkdir -p ~/.gemini/skills/intent-map
tar -xzf intent-map.tar.gz -C ~/.gemini/skills/intent-map --strip-components=1
```

Point Gemini at `SKILL.md` (via `GEMINI.md` or prompt context) and let it run `python3 ~/.gemini/skills/intent-map/cli/map.py validate` and `render`.

Classify each demo action with `user_facing`: `true` (User-facing) when someone using the product normally would see or experience the result, otherwise `false` (System). Neither label pauses work or requires human approval.

Mark every new Epic Map with `"handoff": "v1"`, give each demo a concrete `sample_output`, and run the cold-read check (`references/cold-read.md`) before approval.
