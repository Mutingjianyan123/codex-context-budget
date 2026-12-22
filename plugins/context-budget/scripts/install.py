#!/usr/bin/env python3
"""Install helper for Context Budget.

Copies the 6-section compact prompt into $CODEX_HOME/prompts/ and prints the
recommended config.toml additions. It never edits config.toml automatically.

Usage:
  python3 scripts/install.py [--codex-home PATH] [--force]
"""
import argparse
import os
import shutil
import sys

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--codex-home", default=os.environ.get("CODEX_HOME") or "~/.codex")
    parser.add_argument("--force", action="store_true", help="overwrite an existing prompt file")
    args = parser.parse_args()

    home = os.path.expanduser(args.codex_home)
    prompts_dir = os.path.join(home, "prompts")
    os.makedirs(prompts_dir, exist_ok=True)

    src = os.path.join(PLUGIN_ROOT, "prompts", "compact-6sec.md")
    dst = os.path.join(prompts_dir, "compact-6sec.md")
    if os.path.exists(dst) and not args.force:
        print("[skip] prompt already exists: {} (use --force to overwrite)".format(dst))
    else:
        shutil.copyfile(src, dst)
        print("[ok] prompt copied to {}".format(dst))

    snippet = os.path.join(PLUGIN_ROOT, "config", "config.toml.example")
    print("")
    print("Next steps:")
    print("  1. Add this plugin's marketplace to Codex, then install it:")
    print("       codex plugin add context-budget@context-budget-local")
    print("     (or start codex in the codex-context-budget folder and use /plugins)")
    print("  2. Restart Codex, open /hooks, and trust the Context Budget hooks.")
    print("  3. Merge the keys you need from {} into {}.".format(snippet, os.path.join(home, "config.toml")))
    print("     At minimum: experimental_compact_prompt_file = \"{}\"".format(dst))
    print("     and tool_output_token_limit = 6000.")
    return 0


if __name__ == "__main__":
    sys.exit(main())