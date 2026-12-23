#!/usr/bin/env python3
"""PostToolUse hook: measure tool output, log metrics, and run the realtime gate.

v0.3.1 adds a 1000-token realtime compression gate:

1. Scale gate: input + output <= threshold (default 1000) -> unchanged behavior
   (metrics only, stdout 0 bytes).
2. Effectiveness gate: before spilling or replacing, compute the token count of
   the *complete* hook stdout JSON; only compress if out_tok - new_tok >=
   max(min_save_tokens (50), out_tok * min_save_ratio (0.20)).

Codex's PostToolUse does not support updatedToolOutput, so on Codex stdout
stays 0 bytes and no spill is written. Hosts that support it (WorkBuddy CLI /
CodeBuddy Code / IDE hooks) can set CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT=1 or
settings.json {"updated_tool_output": true} to receive the replacement JSON.
"""
import datetime
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def _text_of(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def _measure(value):
    """Return (text, chars, lines) for the tool result, tolerant of any shape."""
    if value is None:
        return "", 0, 0
    text = _text_of(value)
    return text, len(text), text.count("\n") + 1


def _input_text(payload):
    for key in ("tool_input", "toolInput", "tool_args", "arguments", "input", "prompt", "user_prompt"):
        if key in payload and payload[key] is not None:
            return _text_of(payload[key])
    return ""


def _spill_path(tool, text):
    digest = hashlib.sha1(text.encode("utf-8", errors="replace")).hexdigest()[:8]
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    safe_tool = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(tool))[:32] or "tool"
    spill_dir = os.path.join(c.data_dir(), "spill")
    return os.path.abspath(os.path.join(spill_dir, "{}-{}-{}.log".format(stamp, safe_tool, digest)))


def _build_summary(text, lines, chars, out_tok, spill_path, keep_chars):
    keep = max(0, int(keep_chars))
    head = text[:keep] if keep else ""
    tail = text[-keep:] if keep and len(text) > keep else ""
    parts = [
        "[Context Budget] 输出已落盘：{} 行 / {} 字符 / ~{} tokens。".format(lines, chars, out_tok),
        "完整文件：{}".format(spill_path),
        "回查方式：按 path:line 读取片段，不要重读全文。",
    ]
    if head:
        parts.append("头：" + head)
    if tail:
        parts.append("尾：" + tail)
    return "\n".join(parts)


def _log(tool, chars, lines, extra=None):
    record = {
        "ts": c.utc_now(),
        "event": "tool_use",
        "tool": str(tool)[:80],
        "chars": chars,
        "lines": lines,
    }
    if extra:
        record.update(extra)
    c.append_jsonl("metrics.jsonl", record)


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
    text, chars, lines = _measure(resp)

    settings = c.load_settings()
    threshold = c.realtime_threshold(settings)
    if threshold > 0:
        in_tok = c.count_tokens_fast(_input_text(payload), threshold)
        out_tok = c.count_tokens_fast(text, threshold)
        if in_tok + out_tok > threshold and c.updated_tool_output_enabled(settings, payload):
            spill_path = _spill_path(tool, text)
            summary = _build_summary(
                text,
                lines,
                chars,
                out_tok,
                spill_path,
                c.summary_keep_chars(settings),
            )
            emit_json = json.dumps(
                {
                    "continue": True,
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "updatedToolOutput": summary,
                    },
                },
                ensure_ascii=False,
            )
            new_tok = c.count_tokens(emit_json)
            gain = out_tok - new_tok
            need = max(c.min_save_tokens(settings), out_tok * c.min_save_ratio(settings))
            if gain >= need:
                try:
                    os.makedirs(os.path.dirname(spill_path), exist_ok=True)
                    with open(spill_path, "w", encoding="utf-8", newline="") as fh:
                        fh.write(text)
                except Exception:
                    _log(tool, chars, lines)
                    return 0
                _log(
                    tool,
                    chars,
                    lines,
                    {
                        "spilled_path": spill_path,
                        "input_tokens": in_tok,
                        "output_tokens": out_tok,
                        "compressed_tokens": new_tok,
                        "saved_tokens": gain,
                        "compressed": True,
                    },
                )
                sys.stdout.write(emit_json)
                return 0
    # Below the scale gate, ineffective compression, or host without
    # updatedToolOutput support: keep the original zero-stdout behavior.
    _log(tool, chars, lines)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
