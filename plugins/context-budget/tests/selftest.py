#!/usr/bin/env python3
"""Self-test for Context Budget hooks and report script (stdlib only).

Usage: python3 tests/selftest.py
Uses a temporary CODEX_HOME so it never touches real logs.
"""
import json
import os
import subprocess
import sys
import tempfile

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(PLUGIN_ROOT, "hooks", "scripts")
SCRIPTS = os.path.join(PLUGIN_ROOT, "scripts")


def run(script_path, payload=None, env=None):
    return subprocess.run(
        [sys.executable, script_path],
        input=json.dumps(payload) if payload is not None else "",
        text=True,
        capture_output=True,
        env=env,
        timeout=30,
    )


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def main():
    tmp = tempfile.mkdtemp(prefix="context-budget-selftest-")
    env = dict(os.environ)
    env["CODEX_HOME"] = tmp
    env["PLUGIN_ROOT"] = PLUGIN_ROOT
    data = os.path.join(tmp, "context-budget")
    failures = []

    def check(name, cond, detail=""):
        if cond:
            print("[PASS] {}".format(name))
        else:
            print("[FAIL] {} {}".format(name, detail))
            failures.append(name)

    # 1. PreCompact
    r = run(os.path.join(HOOKS, "pre_compact.py"), {"trigger": "auto", "session_id": "s1"}, env)
    events = read_text(os.path.join(data, "events.jsonl")) if os.path.exists(os.path.join(data, "events.jsonl")) else ""
    check("PreCompact exits 0", r.returncode == 0, r.stderr)
    check("PreCompact logged", '"event": "PreCompact"' in events and '"trigger": "auto"' in events)

    # 2. SessionStart(compact)
    r = run(os.path.join(HOOKS, "post_compact_guard.py"), {"source": "compact"}, env)
    check("PostCompact guard exits 0", r.returncode == 0, r.stderr)
    check("PostCompact guard prints checklist", "Context Budget" in r.stdout and "关键事实" in r.stdout)

    # 3. PostToolUse
    r = run(os.path.join(HOOKS, "post_tool_use.py"), {"tool_name": "Bash", "tool_response": "x" * 5000}, env)
    metrics = read_text(os.path.join(data, "metrics.jsonl")) if os.path.exists(os.path.join(data, "metrics.jsonl")) else ""
    check("PostToolUse exits 0", r.returncode == 0, r.stderr)
    check("PostToolUse logs tool and size", '"tool": "Bash"' in metrics and '"chars": 5000' in metrics)
    check("PostToolUse stays silent", r.stdout.strip() == "")

    # 4. report.py
    r = run(os.path.join(SCRIPTS, "report.py"), None, env)
    check("report.py exits 0", r.returncode == 0, r.stderr)
    check("report.py prints summary", "Context Budget 报告" in r.stdout and "工具调用" in r.stdout)
    r = run(os.path.join(SCRIPTS, "report.py"), None, env)
    rj = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, "report.py"), "--json"],
        text=True, capture_output=True, env=env, timeout=30,
    )
    try:
        parsed = json.loads(rj.stdout)
        check("report.py --json valid", parsed.get("tool_calls") == 1 and parsed.get("compactions") == 1)
    except Exception as exc:
        check("report.py --json valid", False, str(exc))

    # 5. bad payload tolerance
    r = subprocess.run(
        [sys.executable, os.path.join(HOOKS, "pre_compact.py")],
        input="not json", text=True, capture_output=True, env=env, timeout=30,
    )
    check("garbage stdin tolerated", r.returncode == 0, r.stderr)

    # 6. bad JSON in PostToolUse: log parse_error, never chars=2 (P0 regression)
    metrics_path = os.path.join(data, "metrics.jsonl")
    before = read_text(metrics_path) if os.path.exists(metrics_path) else ""
    r = subprocess.run(
        [sys.executable, os.path.join(HOOKS, "post_tool_use.py")],
        input="{broken", text=True, capture_output=True, env=env, timeout=30,
    )
    after = read_text(metrics_path) if os.path.exists(metrics_path) else ""
    new_line = after[len(before):] if after.startswith(before) else after
    check("PostToolUse bad JSON exits 0", r.returncode == 0, r.stderr)
    check(
        "PostToolUse bad JSON logged as parse_error",
        '"event": "tool_use_parse_error"' in new_line and '"chars": 2' not in new_line,
        new_line[:300],
    )

    # 7. >4MB PostToolUse payload must not be truncated (P0 regression)
    big = "x" * 4_200_000
    before = read_text(metrics_path) if os.path.exists(metrics_path) else ""
    r = run(os.path.join(HOOKS, "post_tool_use.py"), {"tool_name": "Bash", "tool_response": big}, env)
    after = read_text(metrics_path) if os.path.exists(metrics_path) else ""
    new_line = after[len(before):] if after.startswith(before) else after
    check("PostToolUse >4MB exits 0", r.returncode == 0, r.stderr)
    check(
        "PostToolUse >4MB keeps full char count",
        '"tool": "Bash"' in new_line and '"chars": 4200000' in new_line,
        new_line[:300],
    )
    check("PostToolUse >4MB stays silent", r.stdout.strip() == "")

    # 8. CRLF payload tolerance + .gitattributes pins LF for hooks
    before = read_text(metrics_path) if os.path.exists(metrics_path) else ""
    r = subprocess.run(
        [sys.executable, os.path.join(HOOKS, "post_tool_use.py")],
        input='{"tool_name": "Bash", "tool_response": "a\\r\\nb"}\r\n',
        text=True, capture_output=True, env=env, timeout=30,
    )
    after = read_text(metrics_path) if os.path.exists(metrics_path) else ""
    new_line = after[len(before):] if after.startswith(before) else after
    check("PostToolUse CRLF payload parsed", r.returncode == 0 and '"chars": 4' in new_line, new_line[:300])

    repo_root = os.path.dirname(os.path.dirname(PLUGIN_ROOT))
    ga_path = os.path.join(repo_root, ".gitattributes")
    ga = read_text(ga_path) if os.path.exists(ga_path) else ""
    needed = ["*.py text eol=lf", "*.json text eol=lf", "*.md text eol=lf", "*.toml text eol=lf"]
    check(".gitattributes pins LF for hooks", all(item in ga for item in needed), ga[:200])

    # 9. report.py stays <=15 lines after 20+ tool calls
    for i in range(20):
        subprocess.run(
            [sys.executable, os.path.join(HOOKS, "post_tool_use.py")],
            input=json.dumps({"tool_name": "Bash", "tool_response": "y" * (100 + i)}),
            text=True, capture_output=True, env=env, timeout=30,
        )
    r = run(os.path.join(SCRIPTS, "report.py"), None, env)
    report_lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    check("report.py exits 0 with 20+ calls", r.returncode == 0, r.stderr)
    check("report.py output <=15 lines", 0 < len(report_lines) <= 15, "lines={}".format(len(report_lines)))

    print("")
    if failures:
        print("FAILED: {}".format(", ".join(failures)))
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())