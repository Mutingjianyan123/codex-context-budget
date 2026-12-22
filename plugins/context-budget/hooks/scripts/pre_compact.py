#!/usr/bin/env python3
"""PreCompact hook: record that compaction started (payload shape tolerant)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def main():
    payload = c.read_stdin_json()
    rec = {"ts": c.utc_now(), "event": "PreCompact"}
    for key in ("trigger", "session_id", "turn_id", "cwd", "model", "transcript_path"):
        val = payload.get(key)
        if isinstance(val, (str, int, float, bool)) and val != "":
            rec[key] = val if not isinstance(val, str) else val[:300]
    for key in ("token_count", "context_tokens", "tokens", "context_window"):
        val = payload.get(key)
        if isinstance(val, (int, float)):
            rec[key] = val
    c.append_jsonl("events.jsonl", rec)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)