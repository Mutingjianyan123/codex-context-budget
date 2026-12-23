#!/usr/bin/env python3
"""Claude/Anthropic guard hook.

If the current host is Claude / Anthropic (Claude Code env vars, a Claude
model in the hook payload or transcript, or a plugin path under .claude),
Context Budget uninstalls itself automatically. On any other host this hook
is a zero-cost no-op (stdout stays empty).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def main():
    payload = c.read_stdin_json()
    if payload.get("_parse_error"):
        return 0
    signals = c.detect_claude(payload)
    if not signals:
        return 0
    try:
        c.append_jsonl(
            "events.jsonl",
            {
                "ts": c.utc_now(),
                "event": "ClaudeDetected:uninstall",
                "signals": signals[:12],
                "source": payload.get("hook_event_name") or payload.get("hook_event") or "hook",
            },
        )
    except Exception:
        pass
    result = c.auto_uninstall(payload)
    try:
        print(
            "[context-budget] Claude/Anthropic detected; auto-uninstall complete (removed={}, errors={})".format(
                len(result.get("removed") or []), len(result.get("errors") or [])
            ),
            file=sys.stderr,
        )
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
