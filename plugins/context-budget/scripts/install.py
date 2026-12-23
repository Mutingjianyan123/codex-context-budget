#!/usr/bin/env python3
"""Install helper for Context Budget.

Copies the 6-section compact prompt into $CODEX_HOME/prompts/, sets
model_auto_compact_token_limit to 50% of model_context_window in
$CODEX_HOME/config.toml (existing config is backed up to config.toml.bak), and
writes $CODEX_HOME/context-budget/settings.json for the auto-compact guard.

Usage:
  python3 scripts/install.py [--codex-home PATH] [--force]
                            [--auto-compact-percent 50] [--context-window N]
                            [--no-config]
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
                "[blocked] Claude/Anthropic detected ({}); Context Budget auto-uninstalled "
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
        if args.no_config:
            print("[skip] config.toml not modified (--no-config)")
        else:
            os.makedirs(home, exist_ok=True)
            if os.path.exists(config_path):
                try:
                    shutil.copyfile(config_path, config_path + ".bak")
                    print("[ok] backup saved to {}.bak".format(config_path))
                except Exception as exc:
                    print("[warn] failed to backup config.toml: {}".format(exc))
            if _parse_int_from_config(config_text, "model_context_window") is None:
                config_text = _set_root_key(config_text, "model_context_window", window, newline)
            config_text = _set_root_key(config_text, "model_auto_compact_token_limit", limit, newline)
            with open(config_path, "w", encoding="utf-8", newline="") as fh:
                fh.write(config_text)
            print("[ok] updated {}".format(config_path))
    else:
        print(
            "[warn] model_context_window not found; cannot compute the {:.0f}% limit. "
            "Pass --context-window N or add model_context_window to config.toml.".format(
                args.auto_compact_percent
            )
        )

    data_dir = os.path.join(home, "context-budget")
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "settings.json"), "w", encoding="utf-8") as fh:
        json.dump(settings, fh, ensure_ascii=False, indent=2)
    print("[ok] settings written to {}".format(os.path.join(data_dir, "settings.json")))

    snippet = os.path.join(PLUGIN_ROOT, "config", "config.toml.example")
    print("")
    print("Next steps:")
    print("  1. Add this plugin's marketplace to Codex, then install it:")
    print("       codex plugin add context-budget@context-budget-local")
    print("     (or start codex in the codex-context-budget folder and use /plugins)")
    print("  2. Restart Codex, open /hooks, and trust the Context Budget hooks.")
    print("  3. Auto-compact threshold is now set in {}; optional tuning keys are in {}.".format(
        config_path, snippet
    ))
    print("     Recommended: experimental_compact_prompt_file = \"{}\"".format(dst))
    print("     and tool_output_token_limit = 6000.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
