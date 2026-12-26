#!/usr/bin/env python3
"""Summarise Context Turbo logs: tool output sizes and compaction events.

Usage: python3 scripts/report.py [--json] [--dir]
Reads the store dir: $CONTEXT_TURBO_DATA_DIR (legacy CONTEXT_BUDGET_DATA_DIR),
else config.toml `context_turbo_data_dir` / `context_budget_data_dir`,
else $CODEX_HOME/context-turbo (respects CODEX_HOME).
With --dir it prints only the resolved store directory.
For the full stats dashboard run scripts/dashboard.py (web console).
"""
import argparse
import json
import os
import sys

_HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "scripts")
if _HOOKS not in sys.path:
    sys.path.insert(0, _HOOKS)
try:
    import _common as _cb
except Exception:  # pragma: no cover - report must never break
    _cb = None


def codex_home():
    return os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")


def data_dir():
    if _cb is not None:
        return _cb.data_dir()
    return os.path.join(codex_home(), "context-turbo")


def load_jsonl(name):
    path = os.path.join(data_dir(), name)
    rows = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except Exception:
                    continue
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return rows


def kb(n):
    return round(n / 1024.0, 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--dir", action="store_true", help="print the resolved store directory only")
    args = parser.parse_args()

    if args.dir:
        print(data_dir())
        return 0

    metrics = load_jsonl("metrics.jsonl")
    events = load_jsonl("events.jsonl")

    calls = [m for m in metrics if m.get("event") == "tool_use"]
    total_chars = sum(int(m.get("chars") or 0) for m in calls)

    by_tool = {}
    for m in calls:
        tool = str(m.get("tool") or "unknown")
        slot = by_tool.setdefault(tool, {"calls": 0, "chars": 0})
        slot["calls"] += 1
        slot["chars"] += int(m.get("chars") or 0)

    top_tools = sorted(by_tool.items(), key=lambda kv: kv[1]["chars"], reverse=True)[:5]
    biggest = sorted(calls, key=lambda m: int(m.get("chars") or 0), reverse=True)[:3]
    compactions = [e for e in events if e.get("event") == "PreCompact"]

    summary = {
        "store_dir": data_dir(),
        "tool_calls": len(calls),
        "output_kb": kb(total_chars),
        "approx_tokens": int(total_chars / 2.5),
        "top_tools": [
            {"tool": t, "calls": s["calls"], "kb": kb(s["chars"])} for t, s in top_tools
        ],
        "biggest_outputs": [
            {"ts": m.get("ts"), "tool": m.get("tool"), "kb": kb(int(m.get("chars") or 0))}
            for m in biggest
        ],
        "compactions": len(compactions),
        "last_compaction": compactions[-1].get("ts") if compactions else None,
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    print("Context Turbo 报告（粗估，仅本机日志）")
    print(
        "工具调用: {calls} 次 | 输出合计 {kb} KB | 粗估 {tok} tokens".format(
            calls=summary["tool_calls"], kb=summary["output_kb"], tok=summary["approx_tokens"]
        )
    )
    if top_tools:
        print("输出 TOP 工具:")
        for t, s in top_tools:
            print("  - {}: {} 次, {} KB".format(t[:48], s["calls"], kb(s["chars"])))
    if biggest:
        print("最大单条:")
        for m in biggest:
            print("  - {} {} {} KB".format(str(m.get("ts", ""))[:19], str(m.get("tool", ""))[:40], kb(int(m.get("chars") or 0))))
    print("压缩: {} 次 | 最近: {}".format(len(compactions), summary["last_compaction"] or "无记录"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # never break the agent
        print("Context Budget report error: {}".format(exc), file=sys.stderr)
        sys.exit(0)
