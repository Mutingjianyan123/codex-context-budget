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


MAX_STDIN_BYTES = 64_000_000
_READ_CHUNK = 65536


def _read_stdin_bytes(limit):
    """Read at most `limit` bytes from stdin.buffer in chunks."""
    buf = bytearray()
    truncated = False
    while True:
        chunk = sys.stdin.buffer.read(_READ_CHUNK)
        if not chunk:
            break
        room = limit - len(buf)
        if room <= 0:
            truncated = True
            break
        if len(chunk) > room:
            buf.extend(chunk[:room])
            truncated = True
            break
        buf.extend(chunk)
    return bytes(buf), truncated


def read_stdin_json(limit=MAX_STDIN_BYTES):
    """Read a hook JSON payload from stdin (chunked, 64MB cap).

    Never raises and never writes to stdout (stdout stays empty so hooks cost
    zero context). On invalid JSON returns
    {"_parse_error": True, "_bytes": n, "_truncated": bool} instead of {},
    so callers can tell a broken payload from an empty one.
    """
    try:
        if hasattr(sys.stdin, "buffer"):
            raw_bytes, truncated = _read_stdin_bytes(limit)
            raw = raw_bytes.decode("utf-8", errors="replace")
        else:
            raw = sys.stdin.read(limit)
            raw_bytes = raw.encode("utf-8", errors="replace")
            truncated = len(raw_bytes) >= limit
    except Exception as exc:
        print("[context-budget] stdin read failed: {}".format(exc), file=sys.stderr)
        return {"_parse_error": True, "_bytes": 0, "_truncated": False}
    if not raw or not raw.strip():
        return {}
    try:
        obj = json.loads(raw)
    except Exception as exc:
        print(
            "[context-budget] stdin JSON parse failed (bytes={}, truncated={}): {}".format(
                len(raw_bytes), truncated, exc
            ),
            file=sys.stderr,
        )
        return {"_parse_error": True, "_bytes": len(raw_bytes), "_truncated": truncated}
    if truncated:
        print(
            "[context-budget] stdin payload exceeded {} bytes and was truncated".format(limit),
            file=sys.stderr,
        )
    if isinstance(obj, dict):
        return obj
    return {"_value": obj}


def append_jsonl(filename, record):
    """Append one JSON line to ~/.codex/context-budget/<filename>. Never raises."""
    try:
        path = os.path.join(data_dir(), filename)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass