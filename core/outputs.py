"""Per-demo outputs, default output home, and plain-outcome test cases (v0.13.0, epic-map-v4)."""
from __future__ import annotations

import re

from urllib.parse import urlsplit


def is_safe_link(value: object) -> bool:
    """True for an https:// URL with a host, or a relative link with no scheme."""
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text or len(text) > 300:
        return False
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in text) or "\\" in text:
        return False
    if text.startswith("//"):
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    if parts.scheme:
        return parts.scheme.lower() == "https" and bool(parts.netloc)
    return True

OUTPUT_KINDS = ("code", "decision-record", "report", "dataset", "document")
OUTPUT_KIND_LABELS = {
    "code": "Code",
    "decision-record": "Decision record",
    "report": "Report",
    "dataset": "Dataset",
    "document": "Document",
}
DEFAULT_OUTPUT_HOME = "docs/outputs/"

OUTPUT_KEYS = {"kind", "location", "done_test"}
TEST_CASE_KEYS = {"given", "expect"}

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BAD_SCHEME_PREFIX = re.compile(r"^(?:javascript|data|vbscript|file|http):|^//", re.IGNORECASE)
_PLACEHOLDER_EXACT = {
    "tbd", "todo", "pending", "placeholder", "none", "n/a", "na",
    "...", "-", "unassigned", "to be determined", "to be added",
}
_PLACEHOLDER_PREFIX = re.compile(r"^(?:tbd|todo|pending)(?:\s*[:\-\u2013\u2014]|\s+)", re.IGNORECASE)
_BRACKET_PLACEHOLDER = re.compile(r"^(?:<[^>]+>|\[[^\]]+\])$")


def _is_placeholder_text(text: str) -> bool:
    s = text.strip()
    if not s:
        return True
    low = s.lower()
    return low in _PLACEHOLDER_EXACT or bool(_PLACEHOLDER_PREFIX.match(s)) or bool(_BRACKET_PLACEHOLDER.match(s))


def is_placeholder_location(text: object) -> bool:
    """Return True if output.location is a placeholder (allowed until the demo is completed)."""
    if not isinstance(text, str):
        return False
    s = text.strip()
    if not s:
        return True
    if _BAD_SCHEME_PREFIX.match(s):
        return False
    low = s.lower()
    if low in _PLACEHOLDER_EXACT:
        return True
    if _PLACEHOLDER_PREFIX.match(s):
        return True
    if _BRACKET_PLACEHOLDER.match(s):
        return True
    return False


def output_home_of(doc: object) -> str:
    """Return the map's output_home if set and valid, else the documented fallback default."""
    if isinstance(doc, dict):
        home = doc.get("output_home")
        if isinstance(home, str) and home.strip() and is_safe_link(home.strip()):
            return home.strip().rstrip("/") + "/"
    return DEFAULT_OUTPUT_HOME


def resolve_output_link(doc: object, demo: object) -> str | None:
    """Return a safe, non-placeholder href for a demo's output, or None if unavailable/placeholder."""
    if not isinstance(demo, dict):
        return None
    out = demo.get("output")
    if not isinstance(out, dict):
        return None
    loc = out.get("location")
    if not isinstance(loc, str) or not loc.strip() or loc != loc.strip():
        return None
    if is_placeholder_location(loc):
        return None
    if loc.lower().startswith("https://"):
        return loc if is_safe_link(loc) else None
    if out.get("kind") == "code":
        return loc if is_safe_link(loc) else None
    # Non-code relative path: resolve against output_home (or default home for bare filenames).
    explicit_home = None
    if isinstance(doc, dict):
        h = doc.get("output_home")
        if isinstance(h, str) and h.strip() and is_safe_link(h.strip()):
            explicit_home = h.strip().rstrip("/") + "/"
    if explicit_home is not None:
        resolved = loc if loc.startswith(explicit_home) else explicit_home + loc.lstrip("/")
    else:
        resolved = loc if "/" in loc else DEFAULT_OUTPUT_HOME + loc
    return resolved if is_safe_link(resolved) else None


def check_output_home(data: dict, errors: list[str]) -> None:
    """Validate optional map-level output_home."""
    if "output_home" not in data or data["output_home"] is None:
        return
    home = data["output_home"]
    if not isinstance(home, str) or not home.strip() or len(home) > 300:
        errors.append("output_home must be a non-empty string (<= 300 chars)")
        return
    if _CTRL.search(home):
        errors.append("output_home contains control characters")
        return
    if home != home.strip() or not is_safe_link(home):
        errors.append(
            f"output_home {home!r} is not a safe link or path: use an https:// URL or a relative path "
            "(no javascript:, data:, http:, file:, or protocol-relative // links)"
        )


def check_demo_output(
    doc: dict,
    demo: dict,
    did: str,
    errors: list[str],
    warnings: list[str],
    *,
    require_output: bool,
) -> bool:
    """Validate demos[].output. Returns True if output was missing on a v3 map (for summary warning)."""
    if "output" not in demo or demo["output"] is None:
        if require_output:
            errors.append(f"demo {did} needs an output object (kind, location, done_test)")
            return False
        return True
    out = demo["output"]
    if not isinstance(out, dict):
        errors.append(f"demo {did} output must be an object with kind, location, and done_test")
        return False
    extra = set(out) - OUTPUT_KEYS
    if extra:
        errors.append(f"demo {did} output has unknown fields: {', '.join(sorted(extra))}")
    kind = out.get("kind")
    if kind not in OUTPUT_KINDS:
        errors.append(
            f"demo {did} output.kind must be one of {', '.join(OUTPUT_KINDS)}, got {kind!r}"
        )
    loc = out.get("location")
    if not isinstance(loc, str) or not loc.strip() or len(loc) > 300:
        errors.append(f"demo {did} output.location must be a non-empty string (<= 300 chars)")
    elif _CTRL.search(loc):
        errors.append(f"demo {did} output.location contains control characters")
    elif loc != loc.strip():
        errors.append(f"demo {did} output.location must not have leading or trailing whitespace")
    elif is_placeholder_location(loc):
        if demo.get("completed") is True:
            warnings.append(
                f"demo {did} output.location is still a placeholder ({loc!r}) once done; "
                "record the real link or path so the green check links to the output"
            )
    elif not is_safe_link(loc):
        errors.append(
            f"demo {did} output.location {loc!r} is not a safe link or path: use an https:// URL, "
            "a relative path, or a placeholder (e.g. 'TBD') until the demo is done"
        )
    done_test = out.get("done_test")
    if not isinstance(done_test, str) or not 10 <= len(done_test.strip()) <= 500:
        errors.append(f"demo {did} output.done_test must be 10 to 500 characters stating what the output must contain")
    elif _CTRL.search(done_test):
        errors.append(f"demo {did} output.done_test contains control characters")
    elif _is_placeholder_text(done_test):
        errors.append(f"demo {did} output.done_test cannot be a placeholder ({done_test.strip()!r})")
    return False


def check_demo_test_cases(demo: dict, did: str, errors: list[str]) -> None:
    """Validate optional demos[].test_cases: plain outcomes only (given/expect, no kind field)."""
    if "test_cases" not in demo or demo["test_cases"] is None:
        return
    cases = demo["test_cases"]
    if not isinstance(cases, list) or not cases:
        errors.append(f"demo {did} test_cases must be a non-empty list of {{given, expect}} outcomes")
        return
    for i, tc in enumerate(cases):
        if not isinstance(tc, dict):
            errors.append(f"demo {did} test_cases[{i}] must be an object with given and expect")
            continue
        if "kind" in tc:
            errors.append(
                f"demo {did} test_cases[{i}] must state a plain outcome only (given/expect); "
                "do not include a 'kind' field (agents own test methods)"
            )
        extra = set(tc) - TEST_CASE_KEYS - {"kind"}
        if extra:
            errors.append(f"demo {did} test_cases[{i}] has unknown fields: {', '.join(sorted(extra))}")
        given = tc.get("given")
        if not isinstance(given, str) or not 3 <= len(given.strip()) <= 300:
            errors.append(f"demo {did} test_cases[{i}].given must be 3 to 300 characters")
        elif _CTRL.search(given):
            errors.append(f"demo {did} test_cases[{i}].given contains control characters")
        elif _is_placeholder_text(given):
            errors.append(f"demo {did} test_cases[{i}].given cannot be a placeholder")
        expect = tc.get("expect")
        if not isinstance(expect, str) or not 5 <= len(expect.strip()) <= 300:
            errors.append(f"demo {did} test_cases[{i}].expect must be 5 to 300 characters")
        elif _CTRL.search(expect):
            errors.append(f"demo {did} test_cases[{i}].expect contains control characters")
        elif _is_placeholder_text(expect):
            errors.append(f"demo {did} test_cases[{i}].expect cannot be a placeholder")
