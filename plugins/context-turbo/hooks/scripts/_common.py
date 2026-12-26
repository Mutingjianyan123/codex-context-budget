#!/usr/bin/env python3
"""Shared helpers for Context Turbo hooks (stdlib only, Python 3.8+)."""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys


def codex_home():
    raw = os.environ.get("CODEX_HOME") or "~/.codex"
    return os.path.expanduser(raw)


DATA_DIR_ENV = "CONTEXT_TURBO_DATA_DIR"
LEGACY_DATA_DIR_ENV = "CONTEXT_BUDGET_DATA_DIR"


def env_value(suffix):
    """Read CONTEXT_TURBO_<suffix> (v0.3.4-beta name) then legacy CONTEXT_BUDGET_<suffix>."""
    for prefix in ("CONTEXT_TURBO_", "CONTEXT_BUDGET_"):
        val = os.environ.get(prefix + suffix)
        if val is not None:
            return val
    return None
# v0.3.4-beta: renamed plugin (context-turbo). New keys win; legacy context_budget_*
# keys from v0.3.3 installs are still honoured.
_DATA_DIR_KEYS = (
    "context_turbo_data_dir",
    "context_turbo_store_dir",
    "context_budget_data_dir",
    "context_budget_store_dir",
)
LEGACY_DATA_DIR_KEYS = ("context_budget_data_dir", "context_budget_store_dir")
_ENSURED_DIRS = set()


NON_SYSTEM_STORE_NAME = "ContextTurbo"
_NON_SYSTEM_DIR_CACHE = {}


def home_data_dir():
    """Config-adjacent dir under CODEX_HOME: $CODEX_HOME/context-turbo.

    Holds the store_path.txt pointer; also the default store dir when no
    non-system drive is usable, on non-Windows systems, or when CODEX_HOME is
    a custom location (sandbox / tests / --codex-home).
    """
    return os.path.join(codex_home(), "context-turbo")


def uses_standard_codex_home():
    """True when CODEX_HOME resolves to the standard ~/.codex install dir."""
    try:
        return os.path.normcase(os.path.abspath(codex_home())) == os.path.normcase(
            os.path.abspath(os.path.join(os.path.expanduser("~"), ".codex"))
        )
    except Exception:
        return False


def _non_system_drive_dir():
    """First writable '<drive>:\\ContextTurbo' on a non-system drive (D:, E:, ...), or ''.

    Windows only: standard installs keep the default store dir off the system
    drive whenever another writable drive is available.
    """
    if os.name != "nt":
        return ""
    if "dir" in _NON_SYSTEM_DIR_CACHE:
        return _NON_SYSTEM_DIR_CACHE["dir"]
    system_drive = (os.environ.get("SystemDrive") or "C:").rstrip("\\/").upper()
    chosen = ""
    for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
        drive = letter + ":"
        if drive == system_drive:
            continue
        root = drive + os.sep
        try:
            if not os.path.isdir(root):
                continue
        except Exception:
            continue
        candidate = os.path.join(root, NON_SYSTEM_STORE_NAME)
        ok, _err = ensure_dir_writable(candidate)
        if ok:
            chosen = candidate
            break
    _NON_SYSTEM_DIR_CACHE["dir"] = chosen
    return chosen


def default_data_dir():
    """Default store dir.

    Windows standard installs (CODEX_HOME = ~/.codex): first writable
    non-system drive, e.g. D:\\ContextTurbo (then E:\\ContextTurbo, ...); falls
    back to $CODEX_HOME/context-turbo only when no non-system drive is usable.
    Custom CODEX_HOME (sandbox / tests / --codex-home) and non-Windows systems:
    $CODEX_HOME/context-turbo.
    """
    if os.name == "nt" and uses_standard_codex_home():
        non_system = _non_system_drive_dir()
        if non_system:
            return non_system
    return home_data_dir()


def legacy_data_dir():
    """Pre-0.3.4 default store dir: $CODEX_HOME/context-budget (read-only fallback)."""
    return os.path.join(codex_home(), "context-budget")


def normalize_dir_arg(raw):
    """Normalise a user-supplied directory (env/config/CLI) to an absolute path, or ''."""
    if raw is None or isinstance(raw, (bool, int, float)) or not isinstance(raw, str):
        return ""
    text = raw.strip().strip("\"'").strip()
    if not text:
        return ""
    try:
        text = os.path.expandvars(os.path.expanduser(text))
    except Exception:
        return ""
    if not text or text in (".", ".."):
        return ""
    return os.path.abspath(os.path.normpath(text))


def _read_pointer(path):
    try:
        if not os.path.isfile(path):
            return ""
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                return normalize_dir_arg(s)
    except Exception:
        pass
    return ""


def _pointer_dir():
    """Optional pointer file ($CODEX_HOME/context-turbo/store_path.txt) -> custom dir.

    Falls back to the legacy $CODEX_HOME/context-budget/store_path.txt pointer
    written by v0.3.3 installs.
    """
    for base in (home_data_dir(), legacy_data_dir()):
        found = _read_pointer(os.path.join(base, "store_path.txt"))
        if found:
            return found
    return ""


def configured_data_dir():
    """Custom store dir from env / config.toml / pointer file. Returns (path, source)."""
    for env_name in (DATA_DIR_ENV, LEGACY_DATA_DIR_ENV):
        env_dir = normalize_dir_arg(os.environ.get(env_name))
        if env_dir:
            return env_dir, "env:" + env_name
    try:
        cfg = read_config()
    except Exception:
        cfg = {}
    for key in _DATA_DIR_KEYS:
        if key in cfg:
            val = normalize_dir_arg(cfg.get(key))
            if val:
                return val, "config:" + key
    ptr = _pointer_dir()
    if ptr:
        return ptr, "pointer:store_path.txt"
    return "", ""


def ensure_dir_writable(path):
    """Create `path` if needed and verify it is a writable directory. Returns (ok, error)."""
    if not path:
        return False, "empty path"
    try:
        if os.path.exists(path) and not os.path.isdir(path):
            return False, "exists and is not a directory"
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".cb_write_test_{}".format(os.getpid()))
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        try:
            os.remove(probe)
        except Exception:
            pass
        return True, ""
    except Exception as exc:
        return False, str(exc)


def data_dir():
    """Context Turbo store dir (spill dumps, metrics/events logs, state, settings).

    Priority (v0.3.4-beta):
      1. $CONTEXT_TURBO_DATA_DIR (legacy alias: $CONTEXT_BUDGET_DATA_DIR)
      2. config.toml root key `context_turbo_data_dir` / `context_turbo_store_dir`
         (legacy keys `context_budget_data_dir` / `context_budget_store_dir` kept)
      3. $CODEX_HOME/context-turbo/store_path.txt pointer file
         (legacy $CODEX_HOME/context-budget/store_path.txt kept)
      4. default: first writable non-system drive on standard Windows installs
         (D:\ContextTurbo, E:\ContextTurbo, ...); $CODEX_HOME/context-turbo
         otherwise (no other drive, custom CODEX_HOME, non-Windows)
    A custom dir that cannot be created or written falls back to the default dir,
    so hooks never crash on an unmounted / read-only non-system drive.
    """
    custom, _src = configured_data_dir()
    target = custom or default_data_dir()
    if target in _ENSURED_DIRS and os.path.isdir(target):
        return target
    ok, _err = ensure_dir_writable(target)
    if ok:
        _ENSURED_DIRS.add(target)
        return target
    if custom:
        for fallback in (default_data_dir(), home_data_dir()):
            if fallback == target:
                continue
            fok, _ferr = ensure_dir_writable(fallback)
            if fok:
                return fallback
        try:
            os.makedirs(home_data_dir(), exist_ok=True)
        except Exception:
            pass
        return home_data_dir()
    return target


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
        print("[context-turbo] stdin read failed: {}".format(exc), file=sys.stderr)
        return {"_parse_error": True, "_bytes": 0, "_truncated": False}
    if not raw or not raw.strip():
        return {}
    try:
        obj = json.loads(raw)
    except Exception as exc:
        print(
            "[context-turbo] stdin JSON parse failed (bytes={}, truncated={}): {}".format(
                len(raw_bytes), truncated, exc
            ),
            file=sys.stderr,
        )
        return {"_parse_error": True, "_bytes": len(raw_bytes), "_truncated": truncated}
    if truncated:
        print(
            "[context-turbo] stdin payload exceeded {} bytes and was truncated".format(limit),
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
        env_value("AUTO_COMPACT_PERCENT"),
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
    env_val = env_value("CONTEXT_WINDOW") or env_value("WINDOW")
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


_TOKENIZER = None
_TOKENIZER_INIT = False


def _get_tokenizer():
    global _TOKENIZER, _TOKENIZER_INIT
    if not _TOKENIZER_INIT:
        _TOKENIZER_INIT = True
        try:
            import tiktoken  # type: ignore

            _TOKENIZER = tiktoken.get_encoding("o200k_base")
        except Exception:
            _TOKENIZER = None
    return _TOKENIZER


def _as_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def count_tokens(text):
    """Count tokens with o200k_base when tiktoken is installed, else chars/4."""
    text = _as_text(text)
    if not text:
        return 0
    enc = _get_tokenizer()
    if enc is not None:
        try:
            return len(enc.encode(text, disallowed_special=()))
        except Exception:
            pass
    return max(1, (len(text) + 3) // 4)


def count_tokens_fast(text, threshold=1000):
    """Cheap gate for huge outputs; exact count for normal-sized text.

    When len(text) > threshold*16 we already know the output exceeds the gate,
    so avoid encoding up to 64MB with tiktoken and return a conservative
    lower-bound estimate instead.
    """
    text = _as_text(text)
    if not text:
        return 0
    try:
        limit = int(threshold)
    except Exception:
        limit = 1000
    if limit > 0 and len(text) > limit * 16:
        return max(limit + 1, len(text) // 4)
    return count_tokens(text)


def _num_setting(env_key, settings, setting_key, cfg_keys, default):
    raw_values = []
    if env_key.startswith("CONTEXT_BUDGET_"):
        env_val = env_value(env_key[len("CONTEXT_BUDGET_"):])
    else:
        env_val = os.environ.get(env_key)
    if env_val is not None:
        raw_values.append(env_val)
    if isinstance(settings, dict) and setting_key in settings:
        raw_values.append(settings.get(setting_key))
    cfg = read_config()
    for key in cfg_keys:
        if key in cfg:
            raw_values.append(cfg.get(key))
    for raw in raw_values:
        try:
            return float(raw)
        except Exception:
            continue
    return float(default)


def realtime_threshold(settings=None):
    """Realtime gate threshold (tokens). Default 1000; 0 disables the gate."""
    if settings is None:
        settings = load_settings()
    val = _num_setting(
        "CONTEXT_BUDGET_REALTIME_THRESHOLD",
        settings,
        "realtime_compress_threshold",
        ("realtime_compress_threshold",),
        1000,
    )
    return int(val) if val >= 0 else 1000


def min_save_tokens(settings=None):
    if settings is None:
        settings = load_settings()
    val = _num_setting(
        "CONTEXT_BUDGET_MIN_SAVE_TOKENS",
        settings,
        "min_save_tokens",
        ("realtime_min_save_tokens", "min_save_tokens"),
        50,
    )
    return int(val) if val >= 0 else 50


def min_save_ratio(settings=None):
    if settings is None:
        settings = load_settings()
    val = _num_setting(
        "CONTEXT_BUDGET_MIN_SAVE_RATIO",
        settings,
        "min_save_ratio",
        ("realtime_min_save_ratio", "min_save_ratio"),
        0.20,
    )
    return val if 0 <= val <= 1 else 0.20


def summary_keep_chars(settings=None):
    if settings is None:
        settings = load_settings()
    val = _num_setting(
        "CONTEXT_BUDGET_SUMMARY_KEEP_CHARS",
        settings,
        "summary_keep_chars",
        ("realtime_summary_keep_chars",),
        160,
    )
    return int(val) if val >= 0 else 160


def _truthy(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def updated_tool_output_enabled(settings=None, payload=None):
    """Whether the host supports PostToolUse updatedToolOutput replacement.

    Defaults to False for Codex (stdout must stay 0 bytes). Enable for hosts
    such as WorkBuddy CLI / CodeBuddy Code / IDE hooks via env
    CONTEXT_TURBO_UPDATED_TOOL_OUTPUT=1 (legacy: CONTEXT_BUDGET_UPDATED_TOOL_OUTPUT),
    settings.json {"updated_tool_output": true}, or hook payload
    supports_updated_tool_output.
    """
    if settings is None:
        settings = load_settings()
    env_val = env_value("UPDATED_TOOL_OUTPUT")
    if env_val is not None:
        return _truthy(env_val)
    if isinstance(payload, dict):
        if payload.get("supports_updated_tool_output") is True:
            return True
        host = str(payload.get("hook_host") or payload.get("host") or "").strip().lower()
        if host in ("workbuddy", "workbuddy-cli", "codebuddy", "codebuddy-code", "ide", "ide-hooks"):
            return True
    if isinstance(settings, dict) and settings.get("updated_tool_output") is not None:
        return _truthy(settings.get("updated_tool_output"))
    return False


def turn_gate_should_handoff(in_tok, out_tok, summary_tok, settings=None):
    """Turn-level gate for non-hook AIs: only hand off when it truly saves."""
    if settings is None:
        settings = load_settings()
    threshold = realtime_threshold(settings)
    if threshold <= 0:
        return False
    try:
        total = max(0, int(in_tok or 0)) + max(0, int(out_tok or 0))
        summary = max(0, int(summary_tok or 0))
    except Exception:
        return False
    if total <= threshold:
        return False
    gain = total - summary
    need = max(min_save_tokens(settings), total * min_save_ratio(settings))
    return gain >= need


_CLAUDE_ENV_KEYS = (
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_SSE_PORT",
    "CLAUDE_CODE_VERSION",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CONFIG_DIR",
    "CLAUDE_MODEL",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_MODEL",
    "ANTHROPIC_BASE_URL",
)


def _truthy_env(value):
    if value is None:
        return False
    text = str(value).strip().lower()
    return bool(text) and text not in ("0", "false", "no", "off")


def _claude_text(value):
    return isinstance(value, str) and bool(re.search(r"(?i)(claude|anthropic)", value))


def detect_claude(payload=None):
    """Return a list of Claude/Anthropic signals (empty list when not Claude)."""
    signals = []
    for key in _CLAUDE_ENV_KEYS:
        val = os.environ.get(key)
        if key == "CLAUDECODE":
            if _truthy_env(val):
                signals.append("env:CLAUDECODE={}".format(str(val)[:32]))
        elif val and str(val).strip():
            signals.append("env:{}".format(key))
    if isinstance(payload, dict):
        for key in (
            "model",
            "model_name",
            "ai_model",
            "agent",
            "agent_name",
            "client",
            "client_name",
            "app",
            "app_name",
            "provider",
            "model_provider",
            "hook_host",
            "host",
            "source",
        ):
            val = payload.get(key)
            if _claude_text(val):
                signals.append("payload:{}={}".format(key, str(val)[:60]))
        transcript_path = payload.get("transcript_path") or payload.get("transcriptPath")
        if transcript_path:
            normalized = str(transcript_path).replace("\\", "/").lower()
            if "/.claude/" in normalized or "/claude/" in normalized or normalized.endswith("/claude"):
                signals.append("transcript_path:{}".format(str(transcript_path)[:80]))
            latest = latest_context_tokens(transcript_path)
            if latest and _claude_text(str(latest.get("model") or "")):
                signals.append("transcript.model={}".format(str(latest.get("model"))[:60]))
    for var in ("PLUGIN_ROOT", "CONTEXT_TURBO_PLUGIN_ROOT", "CONTEXT_BUDGET_PLUGIN_ROOT"):
        path = os.environ.get(var) or ""
        normalized = path.replace("\\", "/").lower()
        if "/.claude/" in normalized or "/claude/" in normalized or normalized.endswith("/claude"):
            signals.append("{}:{}".format(var, path[:80]))
    # Deduplicate while keeping order.
    seen = set()
    unique = []
    for item in signals:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _is_context_budget_dir(path):
    """True when `path` is a Context Turbo (or legacy Context Budget) plugin dir."""
    if not path or not os.path.isdir(path):
        return False
    try:
        manifest = os.path.join(path, ".codex-plugin", "plugin.json")
        if os.path.isfile(manifest):
            with open(manifest, "r", encoding="utf-8", errors="replace") as fh:
                obj = json.load(fh)
            if isinstance(obj, dict) and obj.get("name") in ("context-turbo", "context-budget"):
                return True
    except Exception:
        pass
    try:
        skill = os.path.join(path, "SKILL.md")
        if os.path.isfile(skill):
            with open(skill, "r", encoding="utf-8", errors="replace") as fh:
                head = fh.read(4096)
            if re.search(r"(?m)^name:\s*(context-turbo|context-budget)\s*$", head):
                return True
    except Exception:
        pass
    return False


def _schedule_rmtree(path):
    """Best-effort delayed deletion for files locked by the current process (Windows)."""
    code = (
        "import shutil, sys, time\n"
        "time.sleep(1.5)\n"
        "shutil.rmtree(sys.argv[1], ignore_errors=True)\n"
    )
    try:
        kwargs = {
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            kwargs["creationflags"] = flags
            kwargs["close_fds"] = True
        else:
            kwargs["start_new_session"] = True
            kwargs["close_fds"] = True
        subprocess.Popen([sys.executable, "-c", code, path], **kwargs)
        return True
    except Exception:
        return False


def _remove_context_budget_dir(path, removed, errors):
    if not _is_context_budget_dir(path):
        return
    try:
        shutil.rmtree(path)
        removed.append(path)
    except Exception as exc:
        errors.append("{}: {}".format(path, exc))
        if _schedule_rmtree(path):
            removed.append(path + " (scheduled)")


def auto_uninstall(payload=None):
    """Uninstall Context Turbo when Claude/Anthropic is detected.

    Removes the installed Codex plugin directory (only when it is exposed via
    PLUGIN_ROOT / CONTEXT_TURBO_PLUGIN_ROOT / CONTEXT_BUDGET_PLUGIN_ROOT and
    validates as context-turbo or legacy context-budget), any installed Claude
    skill directory (~/.claude/skills/context-turbo or context-budget or
    $CLAUDE_CONFIG_DIR/skills/...), the Codex compact prompt and plugin
    settings; metrics/events logs are kept for audit.
    """
    removed = []
    errors = []
    candidates = []
    for var in ("CONTEXT_TURBO_PLUGIN_ROOT", "CONTEXT_BUDGET_PLUGIN_ROOT", "PLUGIN_ROOT"):
        val = os.environ.get(var)
        if val:
            candidates.append(os.path.abspath(os.path.expanduser(val)))
    try:
        computed = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        normalized = computed.replace("\\", "/").lower()
        if "/.claude/" in normalized or "/claude/" in normalized:
            candidates.append(computed)
    except Exception:
        pass
    claude_home = os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"
    for skill_name in ("context-turbo", "context-budget"):
        candidates.append(os.path.join(os.path.expanduser(claude_home), "skills", skill_name))
    if isinstance(payload, dict) and payload.get("cwd"):
        for skill_name in ("context-turbo", "context-budget"):
            candidates.append(os.path.join(str(payload.get("cwd")), ".claude", "skills", skill_name))
    seen = set()
    for path in candidates:
        if path in seen:
            continue
        seen.add(path)
        _remove_context_budget_dir(path, removed, errors)

    if not env_value("SKIP_CODEX_CLI"):
        codex_bin = shutil.which("codex")
        if codex_bin:
            for plugin_name in ("context-turbo", "context-budget"):
                try:
                    subprocess.run(
                        [codex_bin, "plugin", "remove", plugin_name],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=8,
                    )
                    removed.append("codex plugin remove {} (attempted)".format(plugin_name))
                except Exception as exc:
                    errors.append("codex plugin remove {}: {}".format(plugin_name, exc))

    for rel in (
        os.path.join("prompts", "compact-6sec.md"),
        os.path.join("context-turbo", "settings.json"),
        os.path.join("context-turbo", "auto_compact_state.json"),
        os.path.join("context-budget", "settings.json"),
        os.path.join("context-budget", "auto_compact_state.json"),
    ):
        target = os.path.join(codex_home(), rel)
        try:
            if os.path.isfile(target):
                os.remove(target)
                removed.append(target)
        except Exception as exc:
            errors.append("{}: {}".format(target, exc))
    return {"removed": removed, "errors": errors}


def append_jsonl(filename, record):
    """Append one JSON line to <store dir>/<filename>. Never raises."""
    try:
        path = os.path.join(data_dir(), filename)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass
