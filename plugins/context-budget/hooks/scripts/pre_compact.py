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
    try:
        usage = c.latest_context_tokens(payload.get("transcript_path") or c.find_transcript(payload.get("session_id")))
        settings = c.load_settings()
        window = c.context_window(settings)
        if usage:
            rec.setdefault("tokens", usage["tokens"])
            if window:
                rec.setdefault("context_window", window)
                rec["percent"] = round(usage["tokens"] * 100.0 / float(window), 2)
        rec["auto_compact_percent"] = c.auto_compact_percent(settings)
    except Exception:
        pass
    c.append_jsonl("events.jsonl", rec)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)