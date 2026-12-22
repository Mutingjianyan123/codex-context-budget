#!/usr/bin/env python3
"""PostToolUse hook: measure each tool output and append a metrics line.

No stdout on purpose: this hook only does bookkeeping so it costs no context.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def _measure(value):
    """Return (chars, lines) for the tool result, tolerant of any shape."""
    if value is None:
        return 0, 0
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except Exception:
            text = str(value)
    return len(text), text.count("\n") + 1


def main():
    payload = c.read_stdin_json()
    if payload.get("_parse_error"):
        # Do not fall through with an empty payload: that used to be measured as
        # chars=2 and silently corrupt the stats.
        c.append_jsonl(
            "metrics.jsonl",
            {
                "ts": c.utc_now(),
                "event": "tool_use_parse_error",
                "bytes": int(payload.get("_bytes") or 0),
                "truncated": bool(payload.get("_truncated")),
            },
        )
        return 0
    tool = payload.get("tool_name") or payload.get("tool") or payload.get("name") or "unknown"
    resp = None
    for key in ("tool_response", "tool_output", "tool_result", "result", "output"):
        if key in payload:
            resp = payload.get(key)
            break
    if resp is None:
        resp = payload
    chars, lines = _measure(resp)
    c.append_jsonl(
        "metrics.jsonl",
        {
            "ts": c.utc_now(),
            "event": "tool_use",
            "tool": str(tool)[:80],
            "chars": chars,
            "lines": lines,
        },
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)