#!/usr/bin/env python3
"""AutoCompact guard: detect context usage >= threshold (default 50%).

Codex itself performs compaction when model_auto_compact_token_limit is reached
(install.py sets it to 50% of model_context_window). This hook reads the
latest token_usage_record from the session transcript so it can:

- record an AutoCompact:trigger event once per crossing (PostToolUse stays
  silent, stdout = 0 bytes);
- on UserPromptSubmit, if the native auto-compact threshold is NOT configured
  at or below the target, inject one short fallback six-section handoff
  reminder (hookSpecificOutput.additionalContext). If native threshold is
  configured, no extra prompt token is spent.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

STATE_NAME = "auto_compact_state.json"


def evaluate(payload):
    transcript = payload.get("transcript_path") or c.find_transcript(payload.get("session_id"))
    usage = c.latest_context_tokens(transcript)
    if not usage:
        return None
    settings = c.load_settings()
    window = c.context_window(settings)
    if not window:
        return None
    threshold = c.auto_compact_percent(settings)
    percent = round(usage["tokens"] * 100.0 / float(window), 2)
    return {
        "session_id": payload.get("session_id"),
        "transcript_path": transcript,
        "tokens": usage["tokens"],
        "window": window,
        "percent": percent,
        "threshold": threshold,
        "over": percent >= threshold,
    }


def main():
    payload = c.read_stdin_json()
    if payload.get("_parse_error"):
        return 0
    event = payload.get("hook_event_name") or ""
    res = evaluate(payload)
    if res is None:
        return 0

    sid = str(res.get("session_id") or res.get("transcript_path") or "default")
    state = c.load_state(STATE_NAME)
    sessions = state.get("sessions") if isinstance(state.get("sessions"), dict) else {}
    prev = sessions.get(sid) if isinstance(sessions.get(sid), dict) else {}
    was_over = bool(prev.get("over"))
    limit = c.configured_auto_compact_limit()
    native_ok = bool(limit and limit <= res["window"] * res["threshold"] / 100.0 + 1)

    changed = False
    if res["over"]:
        if not was_over:
            c.append_jsonl(
                "events.jsonl",
                {
                    "ts": c.utc_now(),
                    "event": "AutoCompact:trigger",
                    "session_id": res.get("session_id"),
                    "tokens": res["tokens"],
                    "window": res["window"],
                    "percent": res["percent"],
                    "threshold_percent": res["threshold"],
                    "native_limit": limit,
                    "native_configured": native_ok,
                },
            )
        entry = {
            "over": True,
            "notified": bool(prev.get("notified")) or native_ok,
            "last_percent": res["percent"],
            "last_tokens": res["tokens"],
            "window": res["window"],
            "threshold": res["threshold"],
            "ts": c.utc_now(),
        }
        changed = True
        if event == "UserPromptSubmit" and not entry["notified"]:
            msg = (
                "[Context Budget] 上下文已用 {:.0f}%（{}/{} tokens），超过 {:.0f}% 自动压缩线。"
                "请先按六段模板（目标/已完成/关键事实/已否决/待办/指针）输出交接摘要，再继续当前任务。"
            ).format(res["percent"], res["tokens"], res["window"], res["threshold"])
            sys.stdout.write(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "UserPromptSubmit",
                            "additionalContext": msg,
                        }
                    },
                    ensure_ascii=False,
                )
            )
            entry["notified"] = True
        sessions[sid] = entry
    elif was_over:
        c.append_jsonl(
            "events.jsonl",
            {
                "ts": c.utc_now(),
                "event": "AutoCompact:reset",
                "session_id": res.get("session_id"),
                "percent": res["percent"],
            },
        )
        sessions[sid] = {"over": False, "notified": False, "last_percent": res["percent"], "ts": c.utc_now()}
        changed = True

    if changed:
        if len(sessions) > 50:
            items = sorted(sessions.items(), key=lambda kv: str((kv[1] or {}).get("ts") or ""), reverse=True)[:50]
            sessions = dict(items)
        state["sessions"] = sessions
        c.save_state(state, STATE_NAME)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)