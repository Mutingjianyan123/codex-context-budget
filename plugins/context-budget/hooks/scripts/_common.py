#!/usr/bin/env python3
"""Shared helpers for Context Budget hooks (stdlib only, Python 3.8+)."""
import datetime
import json
import os
import sys


def codex_home():
    raw = os.environ.get("CODEX_HOME") or "~/.codex"
    return os.path.expanduser(raw)


def data_dir():
    d = os.path.join(codex_home(), "context-budget")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_stdin_json(limit=4_000_000):
    """Read hook payload from stdin. Never raises; returns {} on any problem."""
    try:
        raw = sys.stdin.read(limit)
        if not raw or not raw.strip():
            return {}
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
        return {"_value": obj}
    except Exception:
        return {}


def append_jsonl(filename, record):
    """Append one JSON line to ~/.codex/context-budget/<filename>. Never raises."""
    try:
        path = os.path.join(data_dir(), filename)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass