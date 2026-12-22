#!/usr/bin/env python3
"""Shared helpers for Context Budget hooks (stdlib only, Python 3.8+)."""
import datetime
import json
import os
import re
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


def _parse_scalar(raw):
    raw = raw.strip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    try:
        return float(raw) if "." in raw else int(raw)
    except Exception:
        return raw.strip("\"'")


def config_path():
    return os.path.join(codex_home(), "config.toml")


def read_config():
    """Read top-level keys from config.toml (best effort, stdlib only)."""
    out = {}
    path = config_path()
    if not os.path.exists(path):
        return out
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                if s.startswith("["):
                    break
                if "=" not in s:
                    continue
                key, val = s.split("=", 1)
                key = key.strip()
                if not re.match(r"^[A-Za-z0-9_.-]+$", key):
                    continue
                val = val.strip()
                if val.startswith('"') or val.startswith("'"):
                    quote = val[0]
                    end = val.find(quote, 1)
                    if end != -1:
                        val = val[: end + 1]
                else:
                    val = val.split("#", 1)[0].strip()
                out[key] = _parse_scalar(val)
    except Exception:
        pass
    return out


def settings_path():
    return os.path.join(data_dir(), "settings.json")


def load_settings():
    try:
        with open(settings_path(), "r", encoding="utf-8") as fh:
            obj = json.load(fh)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def save_settings(settings):
    try:
        with open(settings_path(), "w", encoding="utf-8") as fh:
            json.dump(settings, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass


def auto_compact_percent(settings=None):
    if settings is None:
        settings = load_settings()
    candidates = [
        os.environ.get("CONTEXT_BUDGET_AUTO_COMPACT_PERCENT"),
        settings.get("auto_compact_percent"),
        50.0,
    ]
    for raw in candidates:
        try:
            val = float(raw)
        except Exception:
            continue
        if 1 <= val <= 100:
            return val
    return 50.0


def context_window(settings=None):
    if settings is None:
        settings = load_settings()
    env_val = os.environ.get("CONTEXT_BUDGET_CONTEXT_WINDOW") or os.environ.get("CONTEXT_BUDGET_WINDOW")
    try:
        if env_val and int(str(env_val).strip()) > 0:
            return int(str(env_val).strip())
    except Exception:
        pass
    cfg = read_config()
    for key in ("model_context_window", "context_window"):
        val = cfg.get(key)
        if isinstance(val, (int, float)) and val > 0:
            return int(val)
    val = settings.get("context_window")
    if isinstance(val, (int, float)) and val > 0:
        return int(val)
    return None


def configured_auto_compact_limit():
    cfg = read_config()
    for key in ("model_auto_compact_token_limit", "auto_compact_token_limit"):
        val = cfg.get(key)
        if isinstance(val, (int, float)) and val > 0:
            return int(val)
    return None


def find_transcript(session_id):
    """Fallback: newest transcript file under $CODEX_HOME/sessions containing session_id."""
    if not session_id:
        return None
    root = os.path.join(codex_home(), "sessions")
    best = None
    best_mtime = -1.0
    try:
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                if not name.endswith(".jsonl") or str(session_id) not in name:
                    continue
                p = os.path.join(dirpath, name)
                m = os.path.getmtime(p)
                if m > best_mtime:
                    best, best_mtime = p, m
    except Exception:
        return None
    return best


def latest_context_tokens(transcript_path):
    """Return the last token_usage_record from a Codex transcript, or None.

    Reads a 4MB tail first (fast even on huge transcripts); if no record is
    found there, falls back to a full scan.
    """
    if not transcript_path or not os.path.exists(transcript_path):
        return None
    size = os.path.getsize(transcript_path)
    tail = 4_000_000

    def scan(start):
        try:
            with open(transcript_path, "rb") as fh:
                if start > 0:
                    fh.seek(start)
                data = fh.read().decode("utf-8", errors="replace")
        except Exception:
            return None
        if start > 0:
            nl = data.find("\n")
            data = data[nl + 1:] if nl != -1 else ""
        last = None
        for line in data.splitlines():
            if "token_usage_record" not in line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if obj.get("type") != "token_usage_record":
                continue
            payload = obj.get("payload") or {}
            usage = payload.get("usage") or {}
            tokens = usage.get("total_tokens")
            if tokens is None:
                tokens = int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
            if tokens:
                last = {"tokens": int(tokens), "ts": obj.get("timestamp"), "model": payload.get("model")}
        return last

    res = scan(max(0, size - tail))
    if res is None and size > tail:
        res = scan(0)
    return res


def load_state(name="state.json"):
    try:
        with open(os.path.join(data_dir(), name), "r", encoding="utf-8") as fh:
            obj = json.load(fh)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def save_state(state, name="state.json"):
    try:
        with open(os.path.join(data_dir(), name), "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass


def reset_auto_state(session_id=None):
    """Reset auto-compact crossing state after compaction (or for one session)."""
    state = load_state("auto_compact_state.json")
    sessions = state.get("sessions") if isinstance(state.get("sessions"), dict) else {}
    if session_id:
        sessions[str(session_id)] = {"over": False, "notified": False, "ts": utc_now()}
    else:
        sessions = {}
    state["sessions"] = sessions
    save_state(state, "auto_compact_state.json")


def append_jsonl(filename, record):
    """Append one JSON line to ~/.codex/context-budget/<filename>. Never raises."""
    try:
        path = os.path.join(data_dir(), filename)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass