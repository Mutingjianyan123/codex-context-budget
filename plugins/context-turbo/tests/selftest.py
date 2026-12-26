#!/usr/bin/env python3
"""Self-test for Context Turbo hooks, report and stats dashboard (stdlib only).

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
sys.path.insert(0, HOOKS)
import _common as c  # noqa: E402


def make_tokens(n):
    """Create text whose token count is exactly n (works with or without tiktoken)."""
    for unit in (" a", " x", " the"):
        cand = unit * n
        if c.count_tokens(cand) == n:
            return cand
    return "x" * (n * 4)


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
    tmp = tempfile.mkdtemp(prefix="context-turbo-selftest-")
    env = dict(os.environ)
    env["CODEX_HOME"] = tmp
    env["PLUGIN_ROOT"] = PLUGIN_ROOT
    data = os.path.join(tmp, "context-turbo")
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
    check("PostCompact guard prints checklist", "Context Turbo" in r.stdout and "关键事实" in r.stdout)

    # 3. PostToolUse
    r = run(os.path.join(HOOKS, "post_tool_use.py"), {"tool_name": "Bash", "tool_response": "x" * 5000}, env)
    metrics = read_text(os.path.join(data, "metrics.jsonl")) if os.path.exists(os.path.join(data, "metrics.jsonl")) else ""
    check("PostToolUse exits 0", r.returncode == 0, r.stderr)
    check("PostToolUse logs tool and size", '"tool": "Bash"' in metrics and '"chars": 5000' in metrics)
    check("PostToolUse stays silent", r.stdout.strip() == "")

    # 4. report.py
    r = run(os.path.join(SCRIPTS, "report.py"), None, env)
    check("report.py exits 0", r.returncode == 0, r.stderr)
    check("report.py prints summary", "Context Turbo 报告" in r.stdout and "工具调用" in r.stdout)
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

    # 10. v0.3 auto-compact: install.py sets model_auto_compact_token_limit to 50%
    cfg_path = os.path.join(tmp, "config.toml")
    with open(cfg_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('model = "gpt-5.5"\nmodel_context_window = 1000000\n\n[profiles]\nmodel_auto_compact_token_limit = 999\n')
    install = os.path.join(SCRIPTS, "install.py")
    r = run(install, None, env)
    cfg = read_text(cfg_path)
    root_part = cfg.split("[profiles]", 1)[0]
    settings_path = os.path.join(data, "settings.json")
    settings_obj = json.loads(read_text(settings_path)) if os.path.exists(settings_path) else {}
    check("install.py exits 0", r.returncode == 0, r.stderr)
    check(
        "install.py writes 50% threshold to config.toml root",
        "model_auto_compact_token_limit = 500000" in root_part and "model_context_window = 1000000" in root_part,
        root_part,
    )
    check("install.py leaves table keys untouched", "model_auto_compact_token_limit = 999" in cfg)
    check(
        "install.py writes settings.json",
        settings_obj.get("auto_compact_percent") == 50.0
        and settings_obj.get("context_window") == 1000000
        and settings_obj.get("auto_compact_token_limit") == 500000,
        json.dumps(settings_obj),
    )
    check("install.py copies compact prompt", os.path.exists(os.path.join(tmp, "prompts", "compact-6sec.md")))
    check("install.py backs up config.toml", os.path.exists(cfg_path + ".bak"))
    check(
        "install.py writes realtime gate defaults",
        settings_obj.get("realtime_compress_threshold") == 1000
        and settings_obj.get("min_save_tokens") == 50
        and abs(float(settings_obj.get("min_save_ratio") or 0) - 0.20) < 1e-9,
        json.dumps(settings_obj),
    )

    # 11. auto_compact_guard: below 50% is silent; >50% logs once; PostToolUse stdout=0
    transcript = os.path.join(tmp, "rollout-s1.jsonl")

    def write_usage(tokens):
        with open(transcript, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "session_meta", "payload": {"id": "s1"}}) + "\n")
            fh.write(
                json.dumps(
                    {
                        "type": "token_usage_record",
                        "timestamp": "2026-12-23T10:00:00Z",
                        "payload": {"model": "gpt-5.6-sol", "usage": {"total_tokens": tokens}},
                    }
                )
                + "\n"
            )

    guard = os.path.join(HOOKS, "auto_compact_guard.py")
    events_path = os.path.join(data, "events.jsonl")
    write_usage(400000)
    r = run(guard, {"hook_event_name": "PostToolUse", "session_id": "auto-s1", "transcript_path": transcript}, env)
    ev = read_text(events_path) if os.path.exists(events_path) else ""
    check("auto-compact below 50% silent", r.returncode == 0 and r.stdout.strip() == "" and "AutoCompact:trigger" not in ev, r.stdout)

    write_usage(520000)
    r = run(guard, {"hook_event_name": "PostToolUse", "session_id": "auto-s1", "transcript_path": transcript}, env)
    ev = read_text(events_path) if os.path.exists(events_path) else ""
    trigger_count = ev.count('"event": "AutoCompact:trigger"')
    check("auto-compact >50% logs trigger", r.returncode == 0 and trigger_count == 1 and '"percent": 52.0' in ev, ev[-400:])
    check("auto-compact PostToolUse silent", r.stdout == "", repr(r.stdout[:100]))

    r = run(guard, {"hook_event_name": "PostToolUse", "session_id": "auto-s1", "transcript_path": transcript}, env)
    ev = read_text(events_path) if os.path.exists(events_path) else ""
    check("auto-compact logs crossing once", ev.count('"event": "AutoCompact:trigger"') == 1)

    # 12. with native threshold configured, UserPromptSubmit spends no extra tokens
    r = run(guard, {"hook_event_name": "UserPromptSubmit", "session_id": "auto-s2", "transcript_path": transcript}, env)
    check("auto-compact native configured injects nothing", r.returncode == 0 and r.stdout.strip() == "", r.stdout)

    # 13. fallback: if native threshold is higher than target, inject a one-time reminder
    with open(cfg_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('model_context_window = 1000000\nmodel_auto_compact_token_limit = 900000\n\n[profiles]\n')
    r = run(guard, {"hook_event_name": "UserPromptSubmit", "session_id": "auto-s3", "transcript_path": transcript}, env)
    out_obj = {}
    try:
        out_obj = json.loads(r.stdout) if r.stdout.strip() else {}
    except Exception:
        pass
    add_ctx = (out_obj.get("hookSpecificOutput") or {}).get("additionalContext", "")
    check("auto-compact fallback injects reminder", "50%" in add_ctx and "六段" in add_ctx, r.stdout[:300])
    r2 = run(guard, {"hook_event_name": "UserPromptSubmit", "session_id": "auto-s3", "transcript_path": transcript}, env)
    check("auto-compact fallback reminder only once", r2.stdout.strip() == "", r2.stdout)

    # 14. post-compaction reset + PreCompact usage percent
    r = run(os.path.join(HOOKS, "post_compact_guard.py"), {"source": "compact", "session_id": "auto-s1"}, env)
    r = run(guard, {"hook_event_name": "PostToolUse", "session_id": "auto-s1", "transcript_path": transcript}, env)
    ev = read_text(events_path) if os.path.exists(events_path) else ""
    s1_triggers = sum(
        1
        for line in ev.splitlines()
        if '"event": "AutoCompact:trigger"' in line and '"session_id": "auto-s1"' in line
    )
    check("auto-compact re-arms after compaction", s1_triggers == 2, "s1_triggers={} last={}".format(s1_triggers, ev[-300:]))
    r = run(
        os.path.join(HOOKS, "pre_compact.py"),
        {"trigger": "auto", "session_id": "auto-s4", "transcript_path": transcript},
        env,
    )
    ev = read_text(events_path) if os.path.exists(events_path) else ""
    last_ev = ev.strip().splitlines()[-1] if ev.strip() else ""
    try:
        pre_obj = json.loads(last_ev)
    except Exception:
        pre_obj = {}
    check(
        "PreCompact records usage percent",
        pre_obj.get("event") == "PreCompact" and pre_obj.get("tokens") == 520000 and pre_obj.get("percent") == 52.0,
        last_ev,
    )

    # 15. CRLF config preservation and root insertion before [table]
    tmp_crlf = tempfile.mkdtemp(prefix="context-budget-crlf-")
    env_crlf = dict(env)
    env_crlf["CODEX_HOME"] = tmp_crlf
    crlf_cfg = os.path.join(tmp_crlf, "config.toml")
    with open(crlf_cfg, "wb") as fh:
        fh.write(b'model = "gpt-5.5"\r\nmodel_context_window = 1000000\r\n\r\n[profiles]\r\nmodel_auto_compact_token_limit = 999\r\n')
    r = run(install, None, env_crlf)
    with open(crlf_cfg, "rb") as fh:
        raw = fh.read()
    root_raw = raw.split(b"[profiles]", 1)[0]
    check("install.py CRLF preserved", r.returncode == 0 and b"\r\n" in raw and b"model_auto_compact_token_limit = 500000\r\n" in root_raw, repr(raw[:200]))
    check("install.py CRLF table untouched", b"model_auto_compact_token_limit = 999\r\n" in raw)

    # 16. v0.3.1 realtime compression gate (1000 tokens + effectiveness gate)
    tmp_rt = tempfile.mkdtemp(prefix="context-budget-rt-")
    env_rt = dict(os.environ)
    env_rt["CODEX_HOME"] = tmp_rt
    env_rt["CONTEXT_TURBO_UPDATED_TOOL_OUTPUT"] = "1"
    rt_data = os.path.join(tmp_rt, "context-turbo")
    rt_metrics = os.path.join(rt_data, "metrics.jsonl")
    rt_spill_dir = os.path.join(rt_data, "spill")

    def rt_run(payload, extra_env=None):
        e = dict(env_rt)
        if extra_env:
            e.update(extra_env)
        return run(os.path.join(HOOKS, "post_tool_use.py"), payload, e)

    def spill_files():
        return sorted(os.listdir(rt_spill_dir)) if os.path.isdir(rt_spill_dir) else []

    # below threshold: 625 tokens -> silent, no spill, no compressed
    before = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    r = rt_run({"tool_name": "Bash", "tool_response": make_tokens(625)})
    after = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    new_line = after[len(before):] if after.startswith(before) else after
    check(
        "realtime gate below threshold silent",
        r.returncode == 0 and r.stdout == "" and not spill_files() and '"compressed"' not in new_line,
        "stdout={} files={} metrics={}".format(repr(r.stdout[:80]), spill_files(), new_line[:200]),
    )

    # exact threshold: 1000 tokens -> boundary uses <=, still silent
    before = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    r = rt_run({"tool_name": "Bash", "tool_response": make_tokens(1000)})
    after = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    new_line = after[len(before):] if after.startswith(before) else after
    check(
        "realtime gate exact threshold silent",
        r.returncode == 0 and r.stdout == "" and not spill_files() and '"compressed"' not in new_line,
        "stdout={} files={} metrics={}".format(repr(r.stdout[:80]), spill_files(), new_line[:200]),
    )

    # Codex host boundary: no updatedToolOutput support -> stdout 0, no spill
    env_codex = dict(env_rt)
    env_codex.pop("CONTEXT_TURBO_UPDATED_TOOL_OUTPUT", None)
    env_codex.pop("CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT", None)
    before_files = spill_files()
    before = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    r = run(
        os.path.join(HOOKS, "post_tool_use.py"),
        {"tool_name": "Bash", "tool_response": make_tokens(5000)},
        env_codex,
    )
    after = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    new_line = after[len(before):] if after.startswith(before) else after
    check(
        "realtime gate Codex host stays silent without spill",
        r.returncode == 0 and r.stdout == "" and spill_files() == before_files and '"compressed"' not in new_line,
        "stdout={} files={} metrics={}".format(repr(r.stdout[:80]), spill_files(), new_line[:200]),
    )

    # above threshold: 5000 output + 10 input -> compresses, full stdout JSON <=300 tok
    big_rt = make_tokens(5000)
    out_tok = c.count_tokens(big_rt)
    before = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    r = rt_run({"tool_name": "Bash", "tool_input": make_tokens(10), "tool_response": big_rt})
    after = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    new_line = after[len(before):] if after.startswith(before) else after
    out_json = {}
    try:
        out_json = json.loads(r.stdout) if r.stdout.strip() else {}
    except Exception:
        pass
    updated = ((out_json.get("hookSpecificOutput") or {}).get("updatedToolOutput")) or ""
    new_tok = c.count_tokens(r.stdout.strip()) if r.stdout.strip() else 10**9
    files = spill_files()
    check(
        "realtime gate above threshold compresses",
        r.returncode == 0
        and "输出已落盘" in updated
        and len(files) == 1
        and c.count_tokens(updated) > 0,
        "stdout={} files={}".format(r.stdout[:200], files),
    )
    check("realtime gate full stdout JSON <=300 tokens", new_tok <= 300, "new_tok={}".format(new_tok))
    saved_ok = (out_tok - new_tok) >= max(50, 0.2 * out_tok)
    check(
        "realtime gate saves >= max(50, 20%)",
        saved_ok,
        "out_tok={} new_tok={} gain={}".format(out_tok, new_tok, out_tok - new_tok),
    )
    check(
        "realtime gate spills full original",
        len(files) == 1 and read_text(os.path.join(rt_spill_dir, files[0])) == big_rt,
    )
    check(
        "realtime gate metrics has compressed fields",
        '"compressed": true' in new_line
        and '"spilled_path":' in new_line
        and '"input_tokens":' in new_line
        and '"output_tokens":' in new_line
        and '"compressed_tokens":' in new_line,
        new_line[:400],
    )

    # ineffective compression: keep huge -> summary bigger than 1050-token output -> stdout 0, no spill
    text_1050 = make_tokens(1050)
    before_files = spill_files()
    before = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    r = rt_run(
        {"tool_name": "Bash", "tool_response": text_1050},
        {"CONTEXT_TURBO_SUMMARY_KEEP_CHARS": "4000"},
    )
    after = read_text(rt_metrics) if os.path.exists(rt_metrics) else ""
    new_line = after[len(before):] if before and after.startswith(before) else after
    check(
        "realtime gate ineffective compression skipped",
        r.returncode == 0
        and r.stdout == ""
        and spill_files() == before_files
        and '"compressed"' not in new_line,
        "stdout={} files={} metrics={}".format(repr(r.stdout[:80]), spill_files(), new_line[:200]),
    )

    # turn gate for non-hook AIs
    tg = {"realtime_compress_threshold": 1000, "min_save_tokens": 50, "min_save_ratio": 0.2}
    check(
        "turn gate below threshold skips handoff",
        c.turn_gate_should_handoff(250, 375, 100, tg) is False,
    )
    check(
        "turn gate above threshold hands off when effective",
        c.turn_gate_should_handoff(400, 800, 200, tg) is True,
    )
    check(
        "turn gate skips ineffective handoff",
        c.turn_gate_should_handoff(400, 800, 1180, tg) is False,
    )

    # 17. v0.3.2 Claude guard: normal host is silent; Claude triggers auto-uninstall
    def clean_claude_env(base):
        e = dict(base)
        for key in list(e.keys()):
            if key == "CLAUDECODE" or key.startswith("CLAUDE_") or key.startswith("ANTHROPIC_"):
                e.pop(key, None)
        return e

    guard = os.path.join(HOOKS, "claude_guard.py")
    guard_home = tempfile.mkdtemp(prefix="context-budget-guard-")
    guard_plugin_ok = os.path.join(guard_home, "plugin-normal")
    os.makedirs(os.path.join(guard_plugin_ok, ".codex-plugin"), exist_ok=True)
    with open(os.path.join(guard_plugin_ok, ".codex-plugin", "plugin.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "context-budget", "version": "0.3.2"}, fh)
    guard_env = clean_claude_env(dict(os.environ))
    guard_env["CODEX_HOME"] = os.path.join(guard_home, "codex-normal")
    guard_env["HOME"] = guard_home
    guard_env["USERPROFILE"] = guard_home
    guard_env["CONTEXT_BUDGET_PLUGIN_ROOT"] = guard_plugin_ok
    guard_env["CONTEXT_BUDGET_SKIP_CODEX_CLI"] = "1"
    r = run(guard, {"hook_event_name": "SessionStart", "model": "gpt-5.6-sol"}, guard_env)
    check(
        "claude guard silent on non-Claude host",
        r.returncode == 0 and r.stdout == "" and os.path.isdir(guard_plugin_ok),
        "stdout={} err={}".format(repr(r.stdout[:80]), r.stderr[:120]),
    )

    # env CLAUDECODE=1 -> removes fake installed plugin + Claude skill dir + prompt/settings
    guard_plugin = os.path.join(guard_home, "plugin-env")
    guard_skill = os.path.join(guard_home, ".claude", "skills", "context-budget")
    for path, manifest in ((guard_plugin, ".codex-plugin/plugin.json"), (guard_skill, "SKILL.md")):
        os.makedirs(os.path.dirname(os.path.join(path, manifest)), exist_ok=True)
        entry = os.path.join(path, manifest)
        if manifest.endswith(".json"):
            with open(entry, "w", encoding="utf-8") as fh:
                json.dump({"name": "context-budget", "version": "0.3.2"}, fh)
        else:
            with open(entry, "w", encoding="utf-8") as fh:
                fh.write("---\nname: context-budget\n---\n")
    guard_codex = os.path.join(guard_home, "codex-env")
    os.makedirs(os.path.join(guard_codex, "prompts"), exist_ok=True)
    os.makedirs(os.path.join(guard_codex, "context-turbo"), exist_ok=True)
    for rel in ("prompts/compact-6sec.md", "context-turbo/settings.json", "context-turbo/auto_compact_state.json"):
        with open(os.path.join(guard_codex, rel), "w", encoding="utf-8") as fh:
            fh.write("{}")
    env_claude = clean_claude_env(dict(os.environ))
    env_claude["CODEX_HOME"] = guard_codex
    env_claude["HOME"] = guard_home
    env_claude["USERPROFILE"] = guard_home
    env_claude["CONTEXT_BUDGET_PLUGIN_ROOT"] = guard_plugin
    env_claude["CONTEXT_BUDGET_SKIP_CODEX_CLI"] = "1"
    env_claude["CLAUDECODE"] = "1"
    r = run(guard, {"hook_event_name": "UserPromptSubmit", "model": "gpt-5.6-sol"}, env_claude)
    guard_events = read_text(os.path.join(guard_codex, "context-turbo", "events.jsonl")) if os.path.exists(
        os.path.join(guard_codex, "context-turbo", "events.jsonl")
    ) else ""
    check(
        "claude guard env CLAUDECODE removes plugin and skill",
        r.returncode == 0
        and not os.path.exists(guard_plugin)
        and not os.path.exists(guard_skill)
        and not os.path.exists(os.path.join(guard_codex, "prompts", "compact-6sec.md"))
        and not os.path.exists(os.path.join(guard_codex, "context-turbo", "settings.json"))
        and "ClaudeDetected:uninstall" in guard_events
        and r.stdout == "",
        "removed_plugin={} removed_skill={} events={} stdout={}".format(
            not os.path.exists(guard_plugin), not os.path.exists(guard_skill), guard_events[-200:], repr(r.stdout[:80])
        ),
    )

    # payload model claude-* -> triggers with no env flag
    guard_plugin2 = os.path.join(guard_home, "plugin-model")
    os.makedirs(os.path.join(guard_plugin2, ".codex-plugin"), exist_ok=True)
    with open(os.path.join(guard_plugin2, ".codex-plugin", "plugin.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "context-budget", "version": "0.3.2"}, fh)
    env_model = clean_claude_env(dict(os.environ))
    env_model["CODEX_HOME"] = os.path.join(guard_home, "codex-model")
    env_model["HOME"] = guard_home
    env_model["USERPROFILE"] = guard_home
    env_model["CONTEXT_BUDGET_PLUGIN_ROOT"] = guard_plugin2
    env_model["CONTEXT_BUDGET_SKIP_CODEX_CLI"] = "1"
    r = run(guard, {"hook_event_name": "SessionStart", "model": "claude-sonnet-4-5"}, env_model)
    check(
        "claude guard payload model triggers uninstall",
        r.returncode == 0 and not os.path.exists(guard_plugin2),
        "removed={} stdout={}".format(not os.path.exists(guard_plugin2), repr(r.stdout[:80])),
    )

    # install.py refuses to install in Claude env and auto-uninstalls
    guard_plugin3 = os.path.join(guard_home, "plugin-install")
    os.makedirs(os.path.join(guard_plugin3, ".codex-plugin"), exist_ok=True)
    with open(os.path.join(guard_plugin3, ".codex-plugin", "plugin.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "context-budget", "version": "0.3.2"}, fh)
    install_codex = os.path.join(guard_home, "codex-install")
    os.makedirs(install_codex, exist_ok=True)
    install_cfg = os.path.join(install_codex, "config.toml")
    with open(install_cfg, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('model_context_window = 1000000\n')
    env_install = clean_claude_env(dict(os.environ))
    env_install["CODEX_HOME"] = install_codex
    env_install["HOME"] = guard_home
    env_install["USERPROFILE"] = guard_home
    env_install["CONTEXT_BUDGET_PLUGIN_ROOT"] = guard_plugin3
    env_install["CONTEXT_BUDGET_SKIP_CODEX_CLI"] = "1"
    env_install["CLAUDECODE"] = "1"
    r = run(install, None, env_install)
    cfg_after = read_text(install_cfg)
    check(
        "install.py blocks Claude env and uninstalls",
        r.returncode == 2
        and "model_auto_compact_token_limit" not in cfg_after
        and not os.path.exists(guard_plugin3)
        and "Claude/Anthropic detected" in r.stderr,
        "rc={} cfg={} stderr={}".format(r.returncode, cfg_after[:120], r.stderr[:160]),
    )

    # Claude Code support removed from docs + guard registered in 4 hook event groups
    unified_skill_dir = os.path.join(repo_root, "plugins", "context-turbo", "skills", "context-turbo")
    adapters_text = read_text(os.path.join(unified_skill_dir, "adapters.md"))
    root_readme = read_text(os.path.join(repo_root, "README.md"))
    hooks_obj = json.loads(read_text(os.path.join(PLUGIN_ROOT, "hooks", "hooks.json")))
    guard_events = []
    for ev_name, groups in (hooks_obj.get("hooks") or {}).items():
        for group in groups:
            for handler in group.get("hooks") or []:
                cmd = str(handler.get("command") or "")
                if "claude_guard.py" in cmd:
                    guard_events.append(ev_name)
    check(
        "Claude Code support removed from docs",
        "| **Claude Code** |" not in adapters_text
        and "| Claude Code |" not in root_readme
        and "Claude / Anthropic 不适用" in adapters_text,
    )
    unified_skill_files = [
        "SKILL.md",
        "system-prompt.md",
        "adapters.md",
        os.path.join("references", "output.md"),
        os.path.join("references", "exploration.md"),
        os.path.join("references", "handoff.md"),
        os.path.join("prompts", "compact-6sec.md"),
    ]
    check(
        "universal/ merged into unified context-turbo skill",
        not os.path.exists(os.path.join(repo_root, "universal"))
        and all(os.path.isfile(os.path.join(unified_skill_dir, rel)) for rel in unified_skill_files)
        and "name: context-turbo" in read_text(os.path.join(unified_skill_dir, "SKILL.md"))
        and "](universal/" not in root_readme,
        "universal_exists={} missing={}".format(
            os.path.exists(os.path.join(repo_root, "universal")),
            [rel for rel in unified_skill_files if not os.path.isfile(os.path.join(unified_skill_dir, rel))],
        ),
    )
    check(
        "claude guard registered in 4 hook event groups",
        sorted(set(guard_events)) == ["PostToolUse", "PreCompact", "SessionStart", "UserPromptSubmit"],
        str(guard_events),
    )

    # 18. v0.3.3 configurable store dir (non-system drive / custom path)
    store_tmp = tempfile.mkdtemp(prefix="context-budget-store-")
    store_home = os.path.join(store_tmp, "codex-store")
    os.makedirs(store_home, exist_ok=True)
    with open(os.path.join(store_home, "config.toml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("model_context_window = 1000000\n")
    custom_store = os.path.join(store_tmp, "D_drive", "CodexContextTurbo")
    env_store = clean_claude_env(dict(os.environ))
    env_store["CODEX_HOME"] = store_home
    env_store["HOME"] = store_tmp
    env_store["USERPROFILE"] = store_tmp
    env_store["CONTEXT_BUDGET_SKIP_CODEX_CLI"] = "1"
    env_store["CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT"] = "1"
    env_store.pop("CONTEXT_BUDGET_DATA_DIR", None)
    env_store.pop("CONTEXT_TURBO_DATA_DIR", None)

    def install_run(home_dir, extra_args):
        return subprocess.run(
            [sys.executable, install, "--codex-home", home_dir] + list(extra_args),
            text=True,
            capture_output=True,
            env=env_store,
            timeout=30,
        )

    big_store = make_tokens(5000)
    r = install_run(store_home, ["--data-dir", custom_store])
    cfg_store = read_text(os.path.join(store_home, "config.toml"))
    r2 = run(
        os.path.join(HOOKS, "post_tool_use.py"),
        {"tool_name": "Bash", "tool_input": make_tokens(10), "tool_response": big_store},
        env_store,
    )
    spill_custom = os.path.join(custom_store, "spill")
    files_custom = sorted(os.listdir(spill_custom)) if os.path.isdir(spill_custom) else []
    report_dir = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, "report.py"), "--dir"],
        text=True,
        capture_output=True,
        env=env_store,
        timeout=30,
    ).stdout.strip()
    check(
        "store dir --data-dir creates dir, persists key, routes hooks and report",
        r.returncode == 0
        and os.path.isdir(custom_store)
        and os.path.exists(os.path.join(custom_store, "settings.json"))
        and os.path.isdir(spill_custom)
        and 'context_turbo_data_dir = "' in cfg_store
        and "输出已落盘" in r2.stdout
        and len(files_custom) == 1
        and read_text(os.path.join(spill_custom, files_custom[0])) == big_store
        and os.path.exists(os.path.join(custom_store, "metrics.jsonl"))
        and not os.path.exists(os.path.join(store_home, "context-turbo", "settings.json"))
        and os.path.normpath(report_dir) == os.path.normpath(custom_store),
        "rc={} dir={} cfg={} stdout={} files={} report_dir={} stderr={}".format(
            r.returncode,
            os.path.isdir(custom_store),
            cfg_store[:160],
            r2.stdout[:80],
            files_custom,
            report_dir,
            r.stderr[:160],
        ),
    )

    # env CONTEXT_BUDGET_DATA_DIR wins over config.toml and auto-creates the dir
    override_dir = os.path.join(store_tmp, "E_drive", "cb-store")
    env_override = dict(env_store)
    env_override["CONTEXT_TURBO_DATA_DIR"] = override_dir
    r = run(
        os.path.join(HOOKS, "post_tool_use.py"),
        {"tool_name": "Bash", "tool_input": make_tokens(10), "tool_response": make_tokens(5000)},
        env_override,
    )
    override_spill = os.path.join(override_dir, "spill")
    override_files = sorted(os.listdir(override_spill)) if os.path.isdir(override_spill) else []
    check(
        "store dir env override wins and auto-creates missing dir",
        r.returncode == 0
        and "输出已落盘" in r.stdout
        and len(override_files) == 1
        and os.path.exists(os.path.join(override_dir, "metrics.jsonl"))
        and len(files_custom) == 1,
        "stdout={} files={}".format(r.stdout[:80], override_files),
    )

    # unusable store dir (path under an existing file): hooks + install fall back to default
    blocker = os.path.join(store_tmp, "not_a_dir")
    with open(blocker, "w", encoding="utf-8") as fh:
        fh.write("x")
    bad_dir = os.path.join(blocker, "sub")
    env_bad = dict(env_store)
    env_bad["CONTEXT_TURBO_DATA_DIR"] = bad_dir
    r = run(
        os.path.join(HOOKS, "post_tool_use.py"),
        {"tool_name": "Bash", "tool_input": make_tokens(10), "tool_response": make_tokens(5000)},
        env_bad,
    )
    fallback_metrics = os.path.join(store_home, "context-turbo", "metrics.jsonl")
    bad_home = os.path.join(store_tmp, "codex-bad")
    os.makedirs(bad_home, exist_ok=True)
    with open(os.path.join(bad_home, "config.toml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("model_context_window = 1000000\n")
    r3 = install_run(bad_home, ["--data-dir", bad_dir])
    check(
        "store dir unusable path warns and falls back to default",
        r.returncode == 0
        and os.path.exists(fallback_metrics)
        and not os.path.exists(bad_dir)
        and r3.returncode == 0
        and "unusable" in r3.stderr
        and "falling back to default" in r3.stderr
        and os.path.exists(os.path.join(bad_home, "context-turbo", "settings.json")),
        "hook_rc={} fallback_metrics={} install_rc={} stderr={} default_settings={}".format(
            r.returncode,
            os.path.exists(fallback_metrics),
            r3.returncode,
            r3.stderr[-240:],
            os.path.exists(os.path.join(bad_home, "context-turbo", "settings.json")),
        ),
    )

    # 19. v0.3.4-beta rename to context-turbo + stats dashboard
    import socket
    import time
    import urllib.request

    plugin_json = json.loads(read_text(os.path.join(PLUGIN_ROOT, ".codex-plugin", "plugin.json")))
    marketplace = json.loads(read_text(os.path.join(repo_root, ".agents", "plugins", "marketplace.json")))
    iface = plugin_json.get("interface") or {}
    check(
        "plugin renamed to context-turbo v0.3.4-beta with dashboard entry",
        plugin_json.get("name") == "context-turbo"
        and plugin_json.get("version") == "0.3.4-beta"
        and str(iface.get("websiteUrl") or "").startswith("http://127.0.0.1:8765")
        and any("统计后台" in str(p) for p in (iface.get("defaultPrompt") or [])),
        json.dumps(plugin_json, ensure_ascii=False)[:300],
    )
    mk_plugins = marketplace.get("plugins") or []
    mk_path = (mk_plugins[0].get("source") or {}).get("path") if mk_plugins else ""
    check(
        "marketplace lists context-turbo and path exists",
        bool(mk_plugins)
        and mk_plugins[0].get("name") == "context-turbo"
        and str(marketplace.get("name") or "") == "context-turbo-local"
        and os.path.isdir(os.path.normpath(os.path.join(repo_root, str(mk_path or "missing")))),
        json.dumps(marketplace, ensure_ascii=False)[:300],
    )
    skill_md = read_text(os.path.join(PLUGIN_ROOT, "skills", "context-turbo", "SKILL.md"))
    check(
        "plugin skill dir renamed and frontmatter updated",
        os.path.isdir(os.path.join(PLUGIN_ROOT, "skills", "context-turbo"))
        and not os.path.isdir(os.path.join(PLUGIN_ROOT, "skills", "context-budget"))
        and "name: context-turbo" in skill_md
        and "dashboard.py" in skill_md,
    )
    dash_events = []
    for ev_name, groups in (hooks_obj.get("hooks") or {}).items():
        for group in groups:
            for handler in group.get("hooks") or []:
                if "dashboard_ensure.py" in str(handler.get("command") or ""):
                    dash_events.append(ev_name)
    check("dashboard ensure hook registered in SessionStart", "SessionStart" in dash_events, str(dash_events))
    html_text = read_text(os.path.join(PLUGIN_ROOT, "assets", "dashboard.html"))
    check(
        "dashboard page bundled without external cdn",
        "Context Turbo" in html_text
        and "/api/stats" in html_text
        and "http://" not in html_text
        and "https://" not in html_text,
    )

    # 19b. v0.3.4-beta sidebar nav entry (primary dashboard entry)
    mcp_json = json.loads(read_text(os.path.join(PLUGIN_ROOT, ".mcp.json")))
    mcp_servers = mcp_json.get("mcpServers") or {}
    ct_srv = mcp_servers.get("context_turbo") or {}
    entry_js = read_text(os.path.join(PLUGIN_ROOT, "assets", "sidebar-entry.js"))
    ps_common = read_text(os.path.join(HOOKS, "common.ps1"))
    ps_bootstrap = read_text(os.path.join(HOOKS, "bootstrap.ps1"))
    ps_activate = read_text(os.path.join(HOOKS, "activate.ps1"))
    ps_mcp = read_text(os.path.join(HOOKS, "mcp-server.ps1"))
    check(
        "plugin manifest wires sidebar entry MCP server",
        plugin_json.get("mcpServers") == "./.mcp.json"
        and "mcp-server.ps1" in " ".join(ct_srv.get("args") or [])
        and str(ct_srv.get("command") or "").lower().startswith("powershell"),
        json.dumps(mcp_json, ensure_ascii=False)[:200],
    )
    check(
        "sidebar entry injector scripts are bundled",
        "sidebar-entry.js" in ps_common
        and "Find-CodexPort" in ps_common
        and "Page.addScriptToEvaluateOnNewDocument" in ps_activate
        and "CodexContextTurbo_1_0" in ps_activate
        and "dashboard.py" in ps_common
        and "--open" in ps_common
        and "activate.ps1" in ps_bootstrap
        and "context_turbo_dashboard" in ps_mcp
        and "tools/list" in ps_mcp,
    )
    check(
        "sidebar entry js renders native nav item with adaptive fallback",
        "统计后台" in entry_js
        and "__CONTEXT_TURBO_NAV__" in entry_js
        and "cloneNode(true)" in entry_js
        and "findAnchor" in entry_js
        and "ensureFallbackHost" in entry_js
        and "127.0.0.1:8765" in entry_js,
    )
    root_readme_entry = read_text(os.path.join(repo_root, "README.md"))
    check(
        "docs describe sidebar nav entry and keep fallback routes",
        "左侧导航栏" in root_readme_entry
        and "sidebar-entry.js" in root_readme_entry
        and "context_turbo_dashboard" in root_readme_entry
        and "websiteUrl" in root_readme_entry,
    )

    # synthetic store for dashboard aggregation
    dash_home = tempfile.mkdtemp(prefix="context-turbo-dash-")
    dash_data = os.path.join(dash_home, "context-turbo")
    os.makedirs(os.path.join(dash_data, "spill"), exist_ok=True)
    with open(os.path.join(dash_data, "spill", "a.log"), "w", encoding="utf-8") as fh:
        fh.write("x" * 2048)
    now_ts = "2026-12-26T08:00:00Z"
    with open(os.path.join(dash_data, "metrics.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"ts": now_ts, "event": "tool_use", "tool": "Bash", "chars": 20000}) + "\n")
        fh.write(
            json.dumps(
                {
                    "ts": now_ts,
                    "event": "tool_use",
                    "tool": "Bash",
                    "chars": 20000,
                    "compressed": True,
                    "input_tokens": 5000,
                    "output_tokens": 5000,
                    "compressed_tokens": 260,
                    "saved_tokens": 4740,
                    "spilled_path": os.path.join(dash_data, "spill", "a.log"),
                }
            )
            + "\n"
        )
        fh.write(json.dumps({"ts": now_ts, "event": "tool_use", "tool": "Read", "chars": 4000, "compressed": False}) + "\n")
        fh.write(json.dumps({"ts": now_ts, "event": "tool_use_parse_error", "bytes": 12}) + "\n")
    with open(os.path.join(dash_data, "events.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            json.dumps(
                {
                    "ts": now_ts,
                    "event": "AutoCompact:trigger",
                    "percent": 52.0,
                    "tokens": 520000,
                    "window": 1000000,
                    "session_id": "s1",
                }
            )
            + "\n"
        )
        fh.write(
            json.dumps(
                {
                    "ts": now_ts,
                    "event": "PreCompact",
                    "trigger": "auto",
                    "tokens": 520000,
                    "context_window": 1000000,
                    "percent": 52.0,
                }
            )
            + "\n"
        )
    with open(os.path.join(dash_data, "auto_compact_state.json"), "w", encoding="utf-8") as fh:
        json.dump(
            {"sessions": {"s9": {"last_percent": 33.0, "last_tokens": 330000, "window": 1000000, "ts": now_ts}}},
            fh,
        )
    env_dash = clean_claude_env(dict(os.environ))
    env_dash["CODEX_HOME"] = dash_home
    env_dash["HOME"] = dash_home
    env_dash["USERPROFILE"] = dash_home
    for key in ("CONTEXT_TURBO_DATA_DIR", "CONTEXT_BUDGET_DATA_DIR"):
        env_dash.pop(key, None)
    dash_script = os.path.join(SCRIPTS, "dashboard.py")

    dash_dir_out = subprocess.run(
        [sys.executable, dash_script, "--dir"],
        text=True, capture_output=True, env=env_dash, timeout=30,
    ).stdout.strip()
    check("dashboard --dir resolves store dir", os.path.normpath(dash_dir_out) == os.path.normpath(dash_data), dash_dir_out)

    rj = subprocess.run(
        [sys.executable, dash_script, "--json"],
        text=True, capture_output=True, env=env_dash, timeout=30,
    )
    stats = {}
    try:
        stats = json.loads(rj.stdout)
    except Exception:
        stats = {}
    rt_stats = stats.get("realtime") or {}
    ac_stats = stats.get("auto_compact") or {}
    check(
        "dashboard --json aggregates compression stats",
        rj.returncode == 0
        and rt_stats.get("compressions") == 1
        and rt_stats.get("saved_tokens") == 4740
        and abs(float(rt_stats.get("avg_save_pct") or 0) - 94.8) < 0.05
        and rt_stats.get("compressed_tokens") == 260
        and ac_stats.get("triggers") == 1
        and ac_stats.get("max_percent") == 52.0
        and (ac_stats.get("current") or {}).get("percent") == 33.0
        and (stats.get("compaction") or {}).get("count") == 1
        and (stats.get("spill") or {}).get("count") == 1
        and (stats.get("spill") or {}).get("bytes") == 2048
        and (stats.get("overview") or {}).get("tool_calls") == 3
        and (stats.get("overview") or {}).get("parse_errors") == 1
        and (stats.get("top_tools") or [{}])[0].get("tool") == "Bash"
        and (stats.get("thresholds") or {}).get("realtime_threshold") == 1000
        and len(stats.get("recent_compressions") or []) == 1
        and len(stats.get("timeline") or []) == 14
        and stats.get("has_data") is True,
        json.dumps(stats, ensure_ascii=False)[:500] + " stderr=" + rj.stderr[:200],
    )

    # empty store -> graceful empty state
    dash_empty_home = tempfile.mkdtemp(prefix="context-turbo-dash-empty-")
    env_dash_empty = dict(env_dash)
    env_dash_empty["CODEX_HOME"] = dash_empty_home
    rj_empty = subprocess.run(
        [sys.executable, dash_script, "--json"],
        text=True, capture_output=True, env=env_dash_empty, timeout=30,
    )
    empty_stats = {}
    try:
        empty_stats = json.loads(rj_empty.stdout)
    except Exception:
        empty_stats = {}
    check(
        "dashboard --json empty store is graceful",
        rj_empty.returncode == 0
        and empty_stats.get("has_data") is False
        and (empty_stats.get("realtime") or {}).get("compressions") == 0
        and (empty_stats.get("recent_events") or []) == []
        and len(empty_stats.get("timeline") or []) == 14,
        rj_empty.stdout[:200] + " stderr=" + rj_empty.stderr[:200],
    )

    # local HTTP server: health / stats / page
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    dash_port = sock.getsockname()[1]
    sock.close()
    dash_proc = subprocess.Popen(
        [sys.executable, dash_script, "--host", "127.0.0.1", "--port", str(dash_port)],
        env=env_dash,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    health = {}
    http_stats = {}
    page = ""
    http_ok = True
    try:
        deadline = time.time() + 10
        while time.time() < deadline:
            if dash_proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen(
                    "http://127.0.0.1:{}/api/health".format(dash_port), timeout=1
                ) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                    break
            except Exception:
                time.sleep(0.12)
        with urllib.request.urlopen("http://127.0.0.1:{}/api/stats".format(dash_port), timeout=3) as resp:
            http_stats = json.loads(resp.read().decode("utf-8"))
        with urllib.request.urlopen("http://127.0.0.1:{}/".format(dash_port), timeout=3) as resp:
            page = resp.read().decode("utf-8")
    except Exception:
        http_ok = False
    finally:
        try:
            dash_proc.terminate()
            dash_proc.wait(timeout=5)
        except Exception:
            try:
                dash_proc.kill()
            except Exception:
                pass
    check(
        "dashboard http server serves health/stats/page",
        http_ok
        and health.get("ok") is True
        and health.get("app") == "context-turbo-dashboard"
        and health.get("version") == "0.3.4-beta"
        and os.path.normpath(str(health.get("store_dir") or "")) == os.path.normpath(dash_data)
        and (http_stats.get("realtime") or {}).get("saved_tokens") == 4740
        and "Context Turbo" in page
        and "/api/stats" in page,
        "health={} ok={} page_len={}".format(health, http_ok, len(page)),
    )

    # dashboard_ensure: disabled by env is silent and starts nothing
    ensure_script = os.path.join(HOOKS, "dashboard_ensure.py")
    env_ensure = dict(env_dash_empty)
    env_ensure["CONTEXT_TURBO_NO_DASHBOARD"] = "1"
    r = run(ensure_script, {"hook_event_name": "SessionStart"}, env_ensure)
    check(
        "dashboard_ensure disabled by env stays silent",
        r.returncode == 0
        and r.stdout == ""
        and not os.path.exists(os.path.join(dash_empty_home, "context-turbo", "dashboard.json")),
        "stdout={} err={}".format(repr(r.stdout[:80]), r.stderr[:200]),
    )
    env_ensure2 = dict(env_dash_empty)
    os.makedirs(os.path.join(dash_empty_home, "context-turbo"), exist_ok=True)
    with open(os.path.join(dash_empty_home, "context-turbo", "settings.json"), "w", encoding="utf-8") as fh:
        json.dump({"dashboard_auto_start": False}, fh)
    r = run(ensure_script, {"hook_event_name": "SessionStart"}, env_ensure2)
    check(
        "dashboard_ensure disabled by settings stays silent",
        r.returncode == 0
        and r.stdout == ""
        and not os.path.exists(os.path.join(dash_empty_home, "context-turbo", "dashboard.json")),
        "stdout={} err={}".format(repr(r.stdout[:80]), r.stderr[:200]),
    )

    # legacy config key + install sync of old/new keys
    legacy_home = os.path.join(store_tmp, "codex-legacy")
    os.makedirs(legacy_home, exist_ok=True)
    legacy_old = os.path.join(store_tmp, "LegacyStore")
    legacy_new = os.path.join(store_tmp, "SyncedStore")
    legacy_cfg_path = os.path.join(legacy_home, "config.toml")
    with open(legacy_cfg_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('model_context_window = 1000000\ncontext_budget_data_dir = "' + legacy_old.replace("\\", "/") + '"\n')
    env_legacy = dict(env_store)
    env_legacy["CODEX_HOME"] = legacy_home
    legacy_dir_out = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, "report.py"), "--dir"],
        text=True, capture_output=True, env=env_legacy, timeout=30,
    ).stdout.strip()
    dash_legacy_dir = subprocess.run(
        [sys.executable, dash_script, "--dir"],
        text=True, capture_output=True, env=env_legacy, timeout=30,
    ).stdout.strip()
    check(
        "legacy context_budget_data_dir still resolved by report and dashboard",
        os.path.normpath(legacy_dir_out) == os.path.normpath(legacy_old)
        and os.path.normpath(dash_legacy_dir) == os.path.normpath(legacy_old),
        "report={} dashboard={}".format(legacy_dir_out, dash_legacy_dir),
    )
    r = subprocess.run(
        [sys.executable, install, "--codex-home", legacy_home, "--data-dir", legacy_new],
        text=True, capture_output=True, env=env_legacy, timeout=30,
    )
    cfg_legacy = read_text(legacy_cfg_path)
    check(
        "install --data-dir writes new key and syncs legacy key",
        r.returncode == 0
        and "context_turbo_data_dir" in cfg_legacy
        and "context_budget_data_dir" in cfg_legacy
        and os.path.basename(legacy_new) in cfg_legacy
        and os.path.basename(legacy_old) not in cfg_legacy,
        "rc={} cfg={} err={}".format(r.returncode, cfg_legacy[:300], r.stderr[:200]),
    )

    # default store dir: standard Windows installs stay off the system drive;
    # custom CODEX_HOME keeps $CODEX_HOME/context-turbo
    old_home = os.environ.get("CODEX_HOME")
    try:
        os.environ["CODEX_HOME"] = tmp
        c._NON_SYSTEM_DIR_CACHE.clear()
        custom_default = c.default_data_dir()
        ok_custom = os.path.normpath(custom_default) == os.path.normpath(data)
        orig_std = c.uses_standard_codex_home
        c.uses_standard_codex_home = lambda: True
        try:
            std_dir = c.default_data_dir()
        finally:
            c.uses_standard_codex_home = orig_std
        c._NON_SYSTEM_DIR_CACHE.clear()
        if os.name == "nt":
            sys_drive = (os.environ.get("SystemDrive") or "C:").rstrip("\\/").upper()
            ok_std = os.path.normpath(std_dir) == os.path.normpath(data) or (
                os.path.basename(std_dir) == c.NON_SYSTEM_STORE_NAME
                and not std_dir.upper().startswith(sys_drive)
                and os.path.isdir(std_dir)
            )
        else:
            ok_std = os.path.normpath(std_dir) == os.path.normpath(data)
        check(
            "default store dir avoids system drive on standard Windows installs",
            ok_custom and ok_std,
            "custom={} standard={}".format(custom_default, std_dir),
        )
    finally:
        if old_home is None:
            os.environ.pop("CODEX_HOME", None)
        else:
            os.environ["CODEX_HOME"] = old_home
        c._NON_SYSTEM_DIR_CACHE.clear()

    print("")
    if failures:
        print("FAILED: {}".format(", ".join(failures)))
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
