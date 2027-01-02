"""Load JSON or YAML map files (stdlib only) and normalize epic-map v1/v2 to v3."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .classify import classify_action, is_legacy_action, legacy_classify_action


def _strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx].rstrip()
    return line.rstrip()


def _split_inline(text: str) -> list[str]:
    items: list[str] = []
    cur: list[str] = []
    depth = 0
    in_s = False
    in_d = False
    esc = False
    for ch in text:
        if esc:
            cur.append(ch)
            esc = False
            continue
        if ch == "\\" and in_d:
            cur.append(ch)
            esc = True
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
            cur.append(ch)
        elif ch == '"' and not in_s:
            in_d = not in_d
            cur.append(ch)
        elif not in_s and not in_d and ch in "[{":
            depth += 1
            cur.append(ch)
        elif not in_s and not in_d and ch in "]}":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0 and not in_s and not in_d:
            items.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        items.append(tail)
    return items


def _parse_scalar(val: str):
    val = val.strip()
    if not val or val in ("null", "~"):
        return None
    if val == "true":
        return True
    if val == "false":
        return False
    if val.startswith('"') and val.endswith('"') and len(val) >= 2:
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return val[1:-1]
    if val.startswith("'") and val.endswith("'") and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in _split_inline(inner)]
    if val.startswith("{") and val.endswith("}"):
        inner = val[1:-1].strip()
        if not inner:
            return {}
        obj = {}
        for part in _split_inline(inner):
            k, sep, v = part.partition(":")
            if not sep:
                raise ValueError(f"invalid inline mapping entry: {part!r}")
            obj[str(_parse_scalar(k.strip()))] = _parse_scalar(v.strip())
        return obj
    if re.fullmatch(r"-?[0-9]+", val):
        return int(val)
    if re.fullmatch(r"-?[0-9]+\.[0-9]+", val):
        return float(val)
    return val


def _find_colon(text: str) -> int:
    in_s = False
    in_d = False
    esc = False
    depth = 0
    for idx, ch in enumerate(text):
        if esc:
            esc = False
            continue
        if ch == "\\" and in_d:
            esc = True
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == ":" and depth == 0:
                if idx + 1 == len(text) or text[idx + 1].isspace():
                    return idx
    return -1


def parse_simple_yaml(text: str):
    """Parse a clean YAML subset (no anchors/tags) using Python stdlib only."""
    raw_lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        cleaned = _strip_comment(raw)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        raw_lines.append((indent, cleaned.lstrip(" ")))

    if not raw_lines:
        return {}

    def parse_block(idx: int, min_indent: int):
        if idx >= len(raw_lines):
            return None, idx
        indent, content = raw_lines[idx]
        if content.startswith("- ") or content == "-":
            return parse_list(idx, indent)
        return parse_map(idx, indent)

    def parse_list(idx: int, list_indent: int):
        out = []
        while idx < len(raw_lines):
            indent, content = raw_lines[idx]
            if indent < list_indent:
                break
            if indent > list_indent:
                raise ValueError(f"unexpected indentation in YAML list near {content!r}")
            if not (content.startswith("- ") or content == "-"):
                break
            rest = content[2:].strip() if content.startswith("- ") else ""
            if not rest:
                idx += 1
                if idx < len(raw_lines) and raw_lines[idx][0] > list_indent:
                    val, idx = parse_block(idx, raw_lines[idx][0])
                    out.append(val)
                else:
                    out.append(None)
            else:
                colon = _find_colon(rest)
                if colon > 0 and not rest.startswith("{") and not rest.startswith("["):
                    key = str(_parse_scalar(rest[:colon].strip()))
                    val_str = rest[colon + 1:].strip()
                    item = {}
                    idx += 1
                    if val_str:
                        item[key] = _parse_scalar(val_str)
                    elif idx < len(raw_lines) and raw_lines[idx][0] > list_indent:
                        item[key], idx = parse_block(idx, raw_lines[idx][0])
                    else:
                        item[key] = None
                    if idx < len(raw_lines) and raw_lines[idx][0] > list_indent:
                        sub_indent = raw_lines[idx][0]
                        sub_map, idx = parse_map(idx, sub_indent)
                        if isinstance(sub_map, dict):
                            item.update(sub_map)
                    out.append(item)
                else:
                    out.append(_parse_scalar(rest))
                    idx += 1
        return out, idx

    def parse_map(idx: int, map_indent: int):
        out = {}
        while idx < len(raw_lines):
            indent, content = raw_lines[idx]
            if indent < map_indent:
                break
            if indent > map_indent:
                raise ValueError(f"unexpected indentation in YAML mapping near {content!r}")
            if content.startswith("- ") or content == "-":
                break
            colon = _find_colon(content)
            if colon < 0:
                raise ValueError(f"expected key: value in YAML near {content!r}")
            key = str(_parse_scalar(content[:colon].strip()))
            val_str = content[colon + 1:].strip()
            idx += 1
            if val_str:
                out[key] = _parse_scalar(val_str)
            elif idx < len(raw_lines) and raw_lines[idx][0] > map_indent:
                out[key], idx = parse_block(idx, raw_lines[idx][0])
            else:
                out[key] = None
        return out, idx

    result, _ = parse_block(0, raw_lines[0][0])
    return result


def load_map_file(path: str | Path) -> dict:
    """Load a JSON or YAML map file from disk."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    stripped = text.lstrip()
    if p.suffix.lower() == ".json" or stripped.startswith("{"):
        data = json.loads(text)
    else:
        data = parse_simple_yaml(text)
    if not isinstance(data, dict):
        raise ValueError(f"{p} does not contain a map object")
    return data


def _slugify(raw: str, prefix: str = "item") -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(raw).lower()).strip("-")
    if not s or not s[0].isalpha():
        s = f"{prefix}-{s}" if s else prefix
    return s[:48]


def v1_to_v3(data: dict) -> dict:
    """Convert an epic-map-v1 object (YAML or JSON) to epic-map-v3."""
    slices = data.get("slices") if isinstance(data.get("slices"), list) else []
    lanes, demos, edges = [], [], []
    id_map: dict[str, str] = {}
    for raw in slices:
        if isinstance(raw, dict) and isinstance(raw.get("id"), str):
            id_map[raw["id"]] = _slugify(raw["id"], prefix="s")

    for raw in slices:
        if not isinstance(raw, dict) or not isinstance(raw.get("id"), str):
            continue
        sid = id_map[raw["id"]]
        lane_id = f"slice-{sid}"
        name = str(raw.get("name") or raw["id"])
        lanes.append({"id": lane_id, "kind": "slice", "name": f"Slice {raw['id']}: {name}"[:60]})
        line = raw.get("demo_line") if isinstance(raw.get("demo_line"), str) else ""
        if len(line.strip()) < 10:
            line = f"Demonstrates {name} end to end."
        demos.append({
            "id": sid,
            "demo": raw.get("demo"),
            "name": name[:64],
            "lane_id": lane_id,
            "phase": raw.get("phase"),
            "value_statement": f"Delivers demonstrable capability: {line}"[:400],
            "demo_line": line[:240],
            "observable": f"What you should expect from this demo: {line}"[:1200],
            "stories": list(raw.get("stories") or []),
            "actions": [{
                "id": _slugify(f"{sid}-show", prefix="act"),
                "summary": line if len(line.strip()) >= 10 else "A person is shown this slice working.",
                "driver": "human-driven",
                "execution": "INTERACTIVE",
                "surfaces": ["ui"],
                "intervention": "person",
                "human_eyes": True,
            }],
        })
        for dep in raw.get("depends_on") or []:
            if isinstance(dep, str):
                dep_slug = id_map.get(dep, _slugify(dep, prefix="s"))
                edges.append({
                    "from": dep_slug,
                    "to": sid,
                    "label": f"Depends on {dep}",
                    "intent": f"This demo relies on slice {dep} being demonstrated and accepted first.",
                })

    epic = data.get("epic") if isinstance(data.get("epic"), dict) else {}
    title = epic.get("title") if isinstance(epic.get("title"), str) else "Epic"
    number = epic.get("number") if isinstance(epic.get("number"), int) and not isinstance(epic.get("number"), bool) else None
    epic_obj: dict = {
        "id": _slugify(f"epic-{number or title}", prefix="epic"),
        "title": title[:140],
        "outcome": f"{title}: a client or product team can observe this working end to end.",
    }
    if number is not None:
        epic_obj["number"] = number
    if isinstance(epic.get("repo"), str) and epic["repo"].strip():
        epic_obj["repo"] = epic["repo"].strip()

    return {
        "kind": "epic-map",
        "template": "epic-map-v3",
        "version": max(1, int(data.get("version") or 1)),
        "epic": epic_obj,
        "approval": {"required": True, "state": "proposed", "approver": "product-team"},
        "stories": list(data.get("stories") or []),
        "lanes": lanes,
        "phases": data.get("phases") if isinstance(data.get("phases"), list) else [],
        "demos": demos,
        "edges": edges,
    }


def v2_to_v3(data: dict) -> dict:
    """Convert an epic-map-v2 object to epic-map-v3, synthesizing value_statement from demo_line."""
    out = json.loads(json.dumps(data))
    out["template"] = "epic-map-v3"
    for demo in out.get("demos") or []:
        if isinstance(demo, dict) and not demo.get("value_statement"):
            dl = str(demo.get("demo_line") or demo.get("name") or "Delivers demonstrable value.")
            demo["value_statement"] = (dl if len(dl.strip()) >= 10 else f"Delivers {dl} for the product team.")[:400]
        for action in (demo.get("actions") or []):
            if isinstance(action, dict) and "execution" not in action:
                action["execution"] = legacy_classify_action(action) if is_legacy_action(action) else classify_action(action)[0]
    return out


def v3_to_v4(data: dict) -> dict:
    """Upgrade an epic-map-v3 object to epic-map-v4, adding placeholder outputs where missing."""
    out = json.loads(json.dumps(data))
    out["template"] = "epic-map-v4"
    for demo in out.get("demos") or []:
        if isinstance(demo, dict) and not isinstance(demo.get("output"), dict):
            basis = str(demo.get("observable") or demo.get("demo_line") or demo.get("name") or "Demonstrable output").strip()
            done_test = basis if len(basis) >= 10 else f"Contains the completed deliverable for {basis}."
            demo["output"] = {
                "kind": "code",
                "location": "TBD",
                "done_test": done_test[:500],
            }
    return out


def normalize_epic_map(data: dict) -> tuple[dict, str]:
    """Normalize epic-map v1, v2, v3, or v4. Returns (normalized_dict, source_template)."""
    if not isinstance(data, dict):
        raise ValueError("epic map must be an object")
    tpl = data.get("template")
    if tpl == "epic-map-v1":
        return v1_to_v3(data), "epic-map-v1"
    if tpl == "epic-map-v2":
        return v2_to_v3(data), "epic-map-v2"
    if tpl == "epic-map-v3":
        return json.loads(json.dumps(data)), "epic-map-v3"
    if tpl == "epic-map-v4":
        return json.loads(json.dumps(data)), "epic-map-v4"
    raise ValueError(f"unsupported epic map template: {tpl!r}")
