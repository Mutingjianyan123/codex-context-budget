#!/usr/bin/env python3
"""SessionStart hook: keep the local Context Turbo stats dashboard running.

Starts a detached, localhost-only (127.0.0.1:8765) dashboard process when it is
not already running, so the Codex sidebar "统计后台" nav entry, the plugin page
websiteUrl (http://127.0.0.1:8765/) and the default prompt "打开 Context Turbo
统计后台" always land on a live page.

Silent (stdout stays 0 bytes, zero context cost) and never blocks the session.
Disable with env CONTEXT_TURBO_NO_DASHBOARD=1 (legacy CONTEXT_BUDGET_NO_DASHBOARD=1)
or settings.json {"dashboard_auto_start": false}.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def main():
    payload = c.read_stdin_json()
    if payload.get("_parse_error"):
        return 0
    try:
        if c._truthy(c.env_value("NO_DASHBOARD") or ""):
            return 0
    except Exception:
        pass
    try:
        settings = c.load_settings()
        if isinstance(settings, dict) and settings.get("dashboard_auto_start") is False:
            return 0
    except Exception:
        pass
    try:
        scripts = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "scripts"
        )
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import dashboard  # noqa: E402

        dashboard.ensure_server(wait=1.2)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)