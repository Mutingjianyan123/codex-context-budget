#!/usr/bin/env python3
"""Install helper for Context Turbo.

Copies the 6-section compact prompt into $CODEX_HOME/prompts/, sets
model_auto_compact_token_limit to 50% of model_context_window in
$CODEX_HOME/config.toml (existing config is backed up to config.toml.bak), and
writes settings.json for the auto-compact guard.

v0.3.4-beta: renamed plugin (context-turbo). The store dir (spill dumps,
metrics/events logs, state, settings) stays configurable and may live on a
non-system drive, e.g. `install.py --data-dir D:\\CodexContextBudget`. It is
persisted as the root key `context_turbo_data_dir` in config.toml (legacy
`context_budget_data_dir` is kept in sync when present) and as a store_path.txt
pointer under $CODEX_HOME/context-turbo for hosts that do not read config.toml.
Hooks also honour the CONTEXT_TURBO_DATA_DIR env var (legacy
CONTEXT_BUDGET_DATA_DIR still works). Unusable paths warn and fall back to the
default store dir: on a standard Windows install (CODEX_HOME = ~/.codex) the
first writable non-system drive, e.g. D:\\ContextTurbo (then E:\\ContextTurbo,
...), never the system drive while another drive is usable; otherwise
$CODEX_HOME/context-turbo.

Usage:
  python3 scripts/install.py [--codex-home PATH] [--force]
                            [--auto-compact-percent 50] [--context-window N]
                            [--data-dir PATH | --reset-data-dir] [--no-config]
"""
import argparse
import json
import os
import shutil
import sys

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS_SCRIPTS = os.path.join(PLUGIN_ROOT, "hooks", "scripts")
if HOOKS_SCRIPTS not in sys.path:
    sys.path.insert(0, HOOKS_SCRIPTS)
import _common as cb  # noqa: E402


def _toml_string(text):
    """TOML basic string for a path (forward slashes so Windows paths need no escaping)."""
    return json.dumps(str(text).replace("\\", "/"), ensure_ascii=False)


def _root_end(lines):
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("[") and not s.startswith("#"):
            return i
    return len(lines)


def _find_root_key(lines, key, end):
    prefix = key + "="
    for i in range(end):
        s = lines[i].strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith(key) and s[len(key):].lstrip().startswith("="):
            return i
    return -1


def _set_root_key(text, key, value, newline="\n"):
    lines = text.splitlines(True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += newline
    end = _root_end(lines)
    idx = _find_root_key(lines, key, end)
    line = "{} = {}".format(key, value) + newline
    if idx != -1:
        lines[idx] = line
    else:
        anchor = _find_root_key(lines, "model_context_window", end)
        if anchor != -1:
            lines.insert(anchor + 1, line)
        else:
            lines.insert(end, line)
    out = "".join(lines)
    if out and not out.endswith(("\n", "\r")):
        out += newline
    return out


DATA_DIR_KEY = "context_turbo_data_dir"
LEGACY_DATA_DIR_KEYS = ("context_budget_data_dir", "context_budget_store_dir")


def _set_data_dir_keys(text, value, newline="\n"):
    """Write the v0.3.4-beta data-dir root key and keep legacy keys in sync if present."""
    text = _set_root_key(text, DATA_DIR_KEY, value, newline)
    for key in LEGACY_DATA_DIR_KEYS:
        lines = text.splitlines(True)
        if _find_root_key(lines, key, _root_end(lines)) != -1:
            text = _set_root_key(text, key, value, newline)
    return text


def _parse_int_from_config(text, key):
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("["):
            break
        if "=" not in s:
            continue
        k, v = s.split("=", 1)
        if k.strip() != key:
            continue
        v = v.split("#", 1)[0].strip().strip("\"'")
        try:
            n = int(float(v))
            return n if n > 0 else None
        except Exception:
            return None
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--codex-home", default=os.environ.get("CODEX_HOME") or "~/.codex")
    parser.add_argument("--force", action="store_true", help="overwrite an existing prompt file")
    parser.add_argument(
        "--auto-compact-percent",
        type=float,
        default=50.0,
        help="auto-compact threshold as %% of model_context_window (default: 50)",
    )
    parser.add_argument(
        "--context-window",
        type=int,
        default=None,
        help="override model_context_window (tokens) used to compute the auto-compact limit",
    )
    parser.add_argument(
        "--no-config",
        action="store_true",
        help="do not edit config.toml; only write settings.json and print the values",
    )
    parser.add_argument(
        "--data-dir",
        default=None,
        help="custom store dir for spill dumps / logs / state, e.g. D:\\CodexContextBudget "
        "(default: first writable non-system drive, e.g. D:\\ContextTurbo, on "
        "standard Windows installs; otherwise $CODEX_HOME/context-turbo)",
    )
    parser.add_argument(
        "--reset-data-dir",
        action="store_true",
        help="drop the custom store dir and go back to the default store dir "
        "(first writable non-system drive, e.g. D:\\ContextTurbo; otherwise "
        "$CODEX_HOME/context-turbo)",
    )
    parser.add_argument(
        "--realtime-threshold",
        type=int,
        default=1000,
        help="realtime gate threshold in tokens (default: 1000; 0 disables the gate)",
    )
    parser.add_argument(
        "--min-save-tokens",
        type=int,
        default=50,
        help="minimum token saving required to compress (default: 50)",
    )
    parser.add_argument(
        "--min-save-ratio",
        type=float,
        default=0.20,
        help="minimum fraction of output tokens saved to compress (default: 0.20)",
    )
    parser.add_argument(
        "--no-realtime-gate",
        action="store_true",
        help="disable the realtime gate (same as --realtime-threshold 0)",
    )
    args = parser.parse_args()
    if not (1 <= args.auto_compact_percent <= 100):
        parser.error("--auto-compact-percent must be between 1 and 100")
    if args.realtime_threshold < 0 or args.min_save_tokens < 0:
        parser.error("--realtime-threshold and --min-save-tokens must be >= 0")
    if not (0 <= args.min_save_ratio <= 1):
        parser.error("--min-save-ratio must be between 0 and 1")
    realtime_threshold = 0 if args.no_realtime_gate else args.realtime_threshold

    home = os.path.expanduser(args.codex_home)
    prev_codex_home = os.environ.get("CODEX_HOME")
    os.environ["CODEX_HOME"] = home
    try:
        signals = cb.detect_claude({"cwd": os.getcwd(), "source": "install"})
        if signals:
            try:
                cb.append_jsonl(
                    "events.jsonl",
                    {
                        "ts": cb.utc_now(),
                        "event": "ClaudeDetected:uninstall",
                        "signals": signals[:12],
                        "source": "install",
                    },
                )
            except Exception:
                pass
            result = cb.auto_uninstall({"cwd": os.getcwd(), "source": "install"})
            print(
                "[blocked] Claude/Anthropic detected ({}); Context Turbo auto-uninstalled "
                "(removed={}, errors={}). Install aborted.".format(
                    ", ".join(signals[:4]),
                    len(result.get("removed") or []),
                    len(result.get("errors") or []),
                ),
                file=sys.stderr,
            )
            return 2
    finally:
        if prev_codex_home is None:
            os.environ.pop("CODEX_HOME", None)
        else:
            os.environ["CODEX_HOME"] = prev_codex_home

    prompts_dir = os.path.join(home, "prompts")
    os.makedirs(prompts_dir, exist_ok=True)

    src = os.path.join(PLUGIN_ROOT, "prompts", "compact-6sec.md")
    dst = os.path.join(prompts_dir, "compact-6sec.md")
    if os.path.exists(dst) and not args.force:
        print("[skip] prompt already exists: {} (use --force to overwrite)".format(dst))
    else:
        shutil.copyfile(src, dst)
        print("[ok] prompt copied to {}".format(dst))

    config_path = os.path.join(home, "config.toml")
    config_text = ""
    newline = "\n"
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8", errors="replace", newline="") as fh:
                config_text = fh.read()
            if "\r\n" in config_text:
                newline = "\r\n"
        except Exception:
            config_text = ""

    window = args.context_window or _parse_int_from_config(config_text, "model_context_window")
    settings = {
        "auto_compact_percent": args.auto_compact_percent,
        "realtime_compress_threshold": realtime_threshold,
        "min_save_tokens": args.min_save_tokens,
        "min_save_ratio": args.min_save_ratio,
    }

    # ── v0.3.3 store dir (custom / non-system drive; v0.3.4-beta context-turbo) ──
    # Pointer lives in $CODEX_HOME/context-turbo; the default store dir itself
    # is resolved by _common.default_data_dir(): first writable non-system
    # drive (e.g. D:\ContextTurbo) on standard Windows installs, otherwise
    # $CODEX_HOME/context-turbo.
    pointer_dir = os.path.join(home, "context-turbo")
    pointer_file = os.path.join(pointer_dir, "store_path.txt")
    legacy_pointer_file = os.path.join(home, "context-budget", "store_path.txt")
    prev_home = os.environ.get("CODEX_HOME")
    os.environ["CODEX_HOME"] = home
    try:
        default_dir = cb.default_data_dir()
    finally:
        if prev_home is None:
            os.environ.pop("CODEX_HOME", None)
        else:
            os.environ["CODEX_HOME"] = prev_home
    custom_dir = None
    if args.reset_data_dir:
        print("[ok] store dir reset to default: {}".format(default_dir))
    elif args.data_dir:
        cand = cb.normalize_dir_arg(args.data_dir)
        ok, err = cb.ensure_dir_writable(cand)
        if ok:
            custom_dir = cand
            print("[ok] custom store dir: {}".format(cand))
        else:
            print(
                "[warn] custom store dir {!r} is unusable ({}); falling back to default {}".format(
                    args.data_dir, err or "invalid path", default_dir
                ),
                file=sys.stderr,
            )
    else:
        prev_home = os.environ.get("CODEX_HOME")
        os.environ["CODEX_HOME"] = home
        try:
            existing, source = cb.configured_data_dir()
        finally:
            if prev_home is None:
                os.environ.pop("CODEX_HOME", None)
            else:
                os.environ["CODEX_HOME"] = prev_home
        if existing and not source.startswith("env:"):
            ok, err = cb.ensure_dir_writable(existing)
            if ok:
                custom_dir = existing
                print("[ok] keeping custom store dir ({}): {}".format(source, existing))
            else:
                print(
                    "[warn] store dir {} ({}) is unusable ({}); falling back to default {}".format(
                        existing, source, err or "invalid path", default_dir
                    ),
                    file=sys.stderr,
                )

    config_dirty = False
    limit = None
    if realtime_threshold > 0:
        print(
            "[ok] realtime gate: <= {} tokens direct pass; min save = max({} tokens, {:.0f}%)".format(
                realtime_threshold, args.min_save_tokens, args.min_save_ratio * 100.0
            )
        )
    else:
        print("[skip] realtime gate disabled (--no-realtime-gate)")
    if window:
        limit = int(round(window * args.auto_compact_percent / 100.0))
        settings["context_window"] = window
        settings["auto_compact_token_limit"] = limit
        print(
            "[ok] auto compact: {:.0f}% of {} -> model_auto_compact_token_limit = {}".format(
                args.auto_compact_percent, window, limit
            )
        )
    else:
        print(
            "[warn] model_context_window not found; cannot compute the {:.0f}% limit. "
            "Pass --context-window N or add model_context_window to config.toml.".format(
                args.auto_compact_percent
            )
        )

    if args.no_config:
        print("[skip] config.toml not modified (--no-config)")
    else:
        if window and limit is not None:
            if _parse_int_from_config(config_text, "model_context_window") is None:
                config_text = _set_root_key(config_text, "model_context_window", window, newline)
            config_text = _set_root_key(config_text, "model_auto_compact_token_limit", limit, newline)
            config_dirty = True
        if (custom_dir or args.reset_data_dir) and os.path.exists(config_path):
            config_text = _set_data_dir_keys(
                config_text,
                _toml_string(custom_dir or ""),
                newline,
            )
            config_dirty = True
        if config_dirty:
            os.makedirs(home, exist_ok=True)
            if os.path.exists(config_path):
                try:
                    shutil.copyfile(config_path, config_path + ".bak")
                    print("[ok] backup saved to {}.bak".format(config_path))
                except Exception as exc:
                    print("[warn] failed to backup config.toml: {}".format(exc))
            with open(config_path, "w", encoding="utf-8", newline="") as fh:
                fh.write(config_text)
            print("[ok] updated {}".format(config_path))

    # Persist the pointer file (works even with --no-config / no config.toml).
    os.makedirs(pointer_dir, exist_ok=True)
    if custom_dir:
        try:
            with open(pointer_file, "w", encoding="utf-8") as fh:
                fh.write(custom_dir + "\n")
        except Exception as exc:
            print("[warn] failed to write pointer {}: {}".format(pointer_file, exc))
        try:
            if os.path.isfile(legacy_pointer_file):
                os.remove(legacy_pointer_file)
        except Exception:
            pass
    else:
        for stale in (pointer_file, legacy_pointer_file):
            try:
                if os.path.isfile(stale):
                    os.remove(stale)
            except Exception:
                pass

    data_dir = custom_dir or default_dir
    os.makedirs(os.path.join(data_dir, "spill"), exist_ok=True)
    settings["data_dir"] = data_dir
    with open(os.path.join(data_dir, "settings.json"), "w", encoding="utf-8") as fh:
        json.dump(settings, fh, ensure_ascii=False, indent=2)
    print("[ok] settings written to {}".format(os.path.join(data_dir, "settings.json")))
    print("[ok] store dir: {} ({})".format(data_dir, "custom" if custom_dir else "default"))

    snippet = os.path.join(PLUGIN_ROOT, "config", "config.toml.example")
    print("")
    print("Next steps:")
    print("  1. Add this plugin's marketplace to Codex, then install it:")
    print("       codex plugin add context-turbo@context-turbo-local")
    print("     (or start codex in the codex-context-budget folder and use /plugins)")
    print("  2. Restart Codex, open /hooks, and trust the Context Turbo hooks.")
    print("  3. Auto-compact threshold is now set in {}; optional tuning keys are in {}.".format(
        config_path, snippet
    ))
    print("     Recommended: experimental_compact_prompt_file = \"{}\"".format(dst))
    print("     and tool_output_token_limit = 6000.")
    print("  4. Stats dashboard: http://127.0.0.1:8765/ (from the Codex plugin page,")
    print("     or run: python3 \"{}/dashboard.py\" --open)".format(
        os.path.dirname(os.path.abspath(__file__))
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
