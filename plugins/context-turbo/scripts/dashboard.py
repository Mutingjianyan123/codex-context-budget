#!/usr/bin/env python3
"""Context Turbo local stats dashboard (stdlib only, Python 3.8+).

Aggregates the Context Turbo store dir (metrics.jsonl / events.jsonl / spill/ /
settings.json / auto_compact_state.json / dashboard.json) and serves a
self-contained local web console focused on compression stats:

  - realtime compressions: count, saved tokens, average saving %, before/after
  - auto-compact triggers (50% line), current usage level, compaction history
  - spilled originals: file count / size / latest files
  - daily trend (last 14 days), top tools by output volume, recent events
  - effective thresholds and store dir info

Usage:
  python dashboard.py                 # foreground server on 127.0.0.1:8765
  python dashboard.py --open          # ensure background server + open browser
  python dashboard.py --ensure        # ensure background server, print URL
  python dashboard.py --json          # print stats JSON once and exit
  python dashboard.py --dir           # print resolved store dir and exit
  python dashboard.py --stop          # stop the background server
Options: --host 127.0.0.1  --port 8765
"""
import argparse
import datetime
import json
import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser

try:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlsplit
except Exception:  # pragma: no cover
    from http.server import BaseHTTPRequestHandler, HTTPServer as ThreadingHTTPServer  # type: ignore
    from urllib.parse import urlsplit  # type: ignore

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_ROOT = os.path.dirname(HERE)
_HOOKS = os.path.join(PLUGIN_ROOT, "hooks", "scripts")
if _HOOKS not in sys.path:
    sys.path.insert(0, _HOOKS)
try:
    import _common as _cb
except Exception:  # pragma: no cover - dashboard must never crash on import
    _cb = None

VERSION = "0.3.4-beta"
APP_ID = "context-turbo-dashboard"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
STATE_NAME = "dashboard.json"
HTML_NAME = "dashboard.html"


# ── paths / env ────────────────────────────────────────────────────────────
def codex_home():
    return os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")


def data_dir():
    if _cb is not None:
        return _cb.data_dir()
    return os.path.join(codex_home(), "context-turbo")


def default_port():
    if _cb is not None:
        for key in ("CONTEXT_TURBO_DASHBOARD_PORT", "CONTEXT_BUDGET_DASHBOARD_PORT"):
            raw = os.environ.get(key)
            if raw:
                try:
                    port = int(str(raw).strip())
                    if 1 <= port <= 65535:
                        return port
                except Exception:
                    pass
    return DEFAULT_PORT


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _as_int(value):
    try:
        if isinstance(value, bool):
            return int(value)
        return int(float(value))
    except Exception:
        return 0


def _pct(part, whole):
    return round(part * 100.0 / float(whole), 2) if whole else 0.0


def load_jsonl(path):
    rows = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except Exception:
                    continue
    except Exception:
        pass
    return rows


def _load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            obj = json.load(fh)
        return obj if isinstance(obj, dict) else default
    except Exception:
        return default


def _file_size(path):
    try:
        return os.path.getsize(path)
    except Exception:
        return 0


def _brief_event(e):
    out = {"ts": e.get("ts"), "event": e.get("event")}
    for key in (
        "percent",
        "tokens",
        "window",
        "context_window",
        "threshold_percent",
        "auto_compact_percent",
        "trigger",
        "session_id",
        "native_configured",
        "native_limit",
        "source",
        "signals",
    ):
        if key in e and e.get(key) is not None:
            out[key] = e.get(key)
    return out


# ── stats aggregation ──────────────────────────────────────────────────────
def build_stats():
    store = data_dir()
    metrics_path = os.path.join(store, "metrics.jsonl")
    events_path = os.path.join(store, "events.jsonl")
    metrics = load_jsonl(metrics_path)
    events = load_jsonl(events_path)

    calls = [m for m in metrics if m.get("event") == "tool_use"]
    parse_errors = [m for m in metrics if m.get("event") == "tool_use_parse_error"]
    compressions = [m for m in calls if m.get("compressed") is True]

    total_chars = sum(max(0, _as_int(m.get("chars"))) for m in calls)
    saved_sum = sum(max(0, _as_int(m.get("saved_tokens"))) for m in compressions)
    out_sum = sum(max(0, _as_int(m.get("output_tokens"))) for m in compressions)
    comp_sum = sum(max(0, _as_int(m.get("compressed_tokens"))) for m in compressions)
    in_sum = sum(max(0, _as_int(m.get("input_tokens"))) for m in compressions)

    # by tool
    by_tool = {}
    for m in calls:
        name = str(m.get("tool") or "unknown")[:64]
        slot = by_tool.setdefault(
            name,
            {"tool": name, "calls": 0, "chars": 0, "compressions": 0, "saved_tokens": 0},
        )
        slot["calls"] += 1
        slot["chars"] += max(0, _as_int(m.get("chars")))
        if m.get("compressed") is True:
            slot["compressions"] += 1
            slot["saved_tokens"] += max(0, _as_int(m.get("saved_tokens")))
    top_tools = sorted(by_tool.values(), key=lambda s: (-s["chars"], -s["calls"]))[:10]
    for s in top_tools:
        s["kb"] = round(s["chars"] / 1024.0, 1)
        s["tokens_est"] = int(round(s["chars"] / 4.0))

    # recent compressions (newest first)
    recent_compressions = []
    for m in list(reversed(compressions[-12:])):
        out_tok = max(0, _as_int(m.get("output_tokens")))
        saved = max(0, _as_int(m.get("saved_tokens")))
        spill_path = str(m.get("spilled_path") or "")
        recent_compressions.append(
            {
                "ts": m.get("ts"),
                "tool": str(m.get("tool") or "unknown")[:64],
                "chars": max(0, _as_int(m.get("chars"))),
                "input_tokens": max(0, _as_int(m.get("input_tokens"))),
                "output_tokens": out_tok,
                "compressed_tokens": max(0, _as_int(m.get("compressed_tokens"))),
                "saved_tokens": saved,
                "saved_pct": _pct(saved, out_tok),
                "spill": os.path.basename(spill_path) if spill_path else None,
            }
        )

    # spill files
    spill_dir = os.path.join(store, "spill")
    spill_files = []
    if os.path.isdir(spill_dir):
        try:
            for name in os.listdir(spill_dir):
                p = os.path.join(spill_dir, name)
                try:
                    if not os.path.isfile(p):
                        continue
                    st = os.stat(p)
                    spill_files.append(
                        {
                            "name": name,
                            "bytes": st.st_size,
                            "mtime": datetime.datetime.fromtimestamp(
                                st.st_mtime, datetime.timezone.utc
                            ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        }
                    )
                except Exception:
                    continue
        except Exception:
            spill_files = []
    spill_files.sort(key=lambda f: str(f.get("mtime") or ""), reverse=True)
    spill_bytes = sum(f["bytes"] for f in spill_files)

    # events
    pre = [e for e in events if e.get("event") == "PreCompact"]
    triggers = [e for e in events if e.get("event") == "AutoCompact:trigger"]
    resets = [e for e in events if e.get("event") == "AutoCompact:reset"]
    claude_hits = [e for e in events if e.get("event") == "ClaudeDetected:uninstall"]

    pre_pcts = [
        float(e.get("percent"))
        for e in pre
        if isinstance(e.get("percent"), (int, float)) and not isinstance(e.get("percent"), bool)
    ]
    auto_pcts = [
        float(e.get("percent"))
        for e in triggers
        if isinstance(e.get("percent"), (int, float)) and not isinstance(e.get("percent"), bool)
    ]

    # settings / thresholds
    settings = {}
    if _cb is not None:
        try:
            settings = _cb.load_settings() or {}
        except Exception:
            settings = {}
    thresholds = {"realtime_threshold": 1000, "min_save_tokens": 50, "min_save_ratio": 0.2}
    thresholds["auto_compact_percent"] = 50.0
    thresholds["context_window"] = None
    thresholds["auto_compact_token_limit"] = None
    if _cb is not None:
        try:
            thresholds["realtime_threshold"] = int(_cb.realtime_threshold(settings))
        except Exception:
            pass
        try:
            thresholds["min_save_tokens"] = int(_cb.min_save_tokens(settings))
        except Exception:
            pass
        try:
            thresholds["min_save_ratio"] = float(_cb.min_save_ratio(settings))
        except Exception:
            pass
        try:
            thresholds["auto_compact_percent"] = float(_cb.auto_compact_percent(settings))
        except Exception:
            pass
        try:
            thresholds["context_window"] = _cb.context_window(settings)
        except Exception:
            pass
        try:
            thresholds["auto_compact_token_limit"] = _cb.configured_auto_compact_limit()
        except Exception:
            pass

    # auto-compact state (current / latest session usage)
    state = _load_json(os.path.join(store, "auto_compact_state.json"), {})
    sessions = state.get("sessions") if isinstance(state.get("sessions"), dict) else {}
    current = None
    for sid, s in sessions.items():
        if not isinstance(s, dict):
            continue
        cand = {
            "session_id": sid,
            "percent": s.get("last_percent"),
            "tokens": s.get("last_tokens"),
            "window": s.get("window"),
            "threshold": s.get("threshold"),
            "over": bool(s.get("over")),
            "notified": bool(s.get("notified")),
            "ts": s.get("ts"),
        }
        if current is None or str(cand.get("ts") or "") > str(current.get("ts") or ""):
            current = cand

    last_trigger = _brief_event(triggers[-1]) if triggers else None
    last_pre = _brief_event(pre[-1]) if pre else None

    # daily timeline (last 14 days, UTC dates from ts)
    today = datetime.datetime.now(datetime.timezone.utc).date()
    day_keys = [
        (today - datetime.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(13, -1, -1)
    ]
    agg = {
        d: {
            "date": d,
            "tool_calls": 0,
            "tool_chars": 0,
            "compressions": 0,
            "saved_tokens": 0,
            "auto_triggers": 0,
            "precompacts": 0,
        }
        for d in day_keys
    }

    def day_of(ts):
        return str(ts)[:10] if isinstance(ts, str) and len(ts) >= 10 else ""

    active_days = set()
    last_activity = None
    for m in calls:
        d = day_of(m.get("ts"))
        if d:
            active_days.add(d)
            if last_activity is None or d > last_activity:
                last_activity = d
        if d in agg:
            slot = agg[d]
            slot["tool_calls"] += 1
            slot["tool_chars"] += max(0, _as_int(m.get("chars")))
            if m.get("compressed") is True:
                slot["compressions"] += 1
                slot["saved_tokens"] += max(0, _as_int(m.get("saved_tokens")))
    for e in triggers:
        d = day_of(e.get("ts"))
        if d in agg:
            agg[d]["auto_triggers"] += 1
        if d:
            active_days.add(d)
    for e in pre:
        d = day_of(e.get("ts"))
        if d in agg:
            agg[d]["precompacts"] += 1
        if d:
            active_days.add(d)

    timeline = [agg[d] for d in day_keys]

    has_data = bool(calls or events or spill_files or parse_errors)
    return {
        "app": APP_ID,
        "version": VERSION,
        "generated_at": utc_now(),
        "store_dir": store,
        "has_data": has_data,
        "active_days": len(active_days),
        "last_activity": last_activity,
        "overview": {
            "tool_calls": len(calls),
            "tool_chars": total_chars,
            "tool_kb": round(total_chars / 1024.0, 1),
            "tool_tokens_est": int(round(total_chars / 4.0)),
            "parse_errors": len(parse_errors),
        },
        "realtime": {
            "compressions": len(compressions),
            "saved_tokens": saved_sum,
            "input_tokens": in_sum,
            "output_tokens": out_sum,
            "compressed_tokens": comp_sum,
            "avg_save_pct": _pct(saved_sum, out_sum),
            "avg_saved_tokens": int(round(saved_sum / len(compressions))) if compressions else 0,
            "share_of_calls_pct": _pct(len(compressions), len(calls)),
        },
        "auto_compact": {
            "triggers": len(triggers),
            "resets": len(resets),
            "max_percent": round(max(auto_pcts), 2) if auto_pcts else None,
            "last_trigger": last_trigger,
            "current": current,
        },
        "compaction": {
            "count": len(pre),
            "last": last_pre,
            "avg_percent": round(sum(pre_pcts) / len(pre_pcts), 2) if pre_pcts else None,
            "max_percent": round(max(pre_pcts), 2) if pre_pcts else None,
        },
        "spill": {
            "count": len(spill_files),
            "bytes": spill_bytes,
            "kb": round(spill_bytes / 1024.0, 1),
            "files": spill_files[:12],
        },
        "claude_uninstalls": len(claude_hits),
        "top_tools": top_tools,
        "recent_compressions": recent_compressions,
        "recent_events": [_brief_event(e) for e in list(reversed(events[-20:]))],
        "timeline": timeline,
        "thresholds": thresholds,
        "files": {
            "metrics_bytes": _file_size(metrics_path),
            "events_bytes": _file_size(events_path),
            "spill_bytes": spill_bytes,
        },
        "exists": {
            "metrics": os.path.exists(metrics_path),
            "events": os.path.exists(events_path),
        },
    }


# ── background state helpers ───────────────────────────────────────────────
def _state_path():
    return os.path.join(data_dir(), STATE_NAME)


def read_state():
    return _load_json(_state_path(), {})


def write_state(state):
    try:
        os.makedirs(data_dir(), exist_ok=True)
        with open(_state_path(), "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass


def clear_state():
    try:
        os.remove(_state_path())
    except Exception:
        pass


def _healthy(host, port, timeout=0.4):
    try:
        import urllib.request

        req = urllib.request.Request(
            "http://{}:{}/api/health".format(host, port), headers={"Cache-Control": "no-store"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(data, dict) and data.get("app") == APP_ID:
                return data
    except Exception:
        return None
    return None


def find_free_port(host, start, tries=30):
    for port in range(int(start), int(start) + int(tries)):
        if port > 65535:
            break
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if os.name != "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
            return port
        except OSError:
            continue
        finally:
            try:
                sock.close()
            except Exception:
                pass
    return 0


def _url(host, port):
    return "http://{}:{}/".format(host, port)


def ensure_server(host=None, port=None, wait=2.5):
    """Make sure a localhost dashboard is running; return its URL or None."""
    host = host or DEFAULT_HOST
    st = read_state()
    try:
        if st and st.get("port") and _healthy(st.get("host") or host, int(st["port"])):
            return _url(st.get("host") or host, int(st["port"]))
    except Exception:
        pass
    try:
        p_default = int(port or default_port())
    except Exception:
        p_default = DEFAULT_PORT
    if _healthy(host, p_default):
        return _url(host, p_default)
    bind_port = int(port) if port else find_free_port(host, p_default)
    if not bind_port:
        return None
    cmd = [
        sys.executable,
        os.path.abspath(__file__),
        "--daemon",
        "--host",
        host,
        "--port",
        str(bind_port),
    ]
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(cmd, **kwargs)
    except Exception:
        return None
    deadline = time.time() + max(0.2, float(wait))
    while time.time() < deadline:
        if _healthy(host, bind_port, timeout=0.25):
            return _url(host, bind_port)
        time.sleep(0.08)
    return None


def stop_server():
    st = read_state()
    stopped = False
    pid = st.get("pid") if isinstance(st, dict) else None
    if pid is not None:
        try:
            os.kill(int(pid), signal.SIGTERM)
            stopped = True
        except Exception:
            stopped = False
    if not stopped and st:
        # PID could be gone; still clear the stale state entry.
        stopped = True
    clear_state()
    return stopped


# ── HTTP server ────────────────────────────────────────────────────────────
def _html_path():
    return os.path.join(PLUGIN_ROOT, "assets", HTML_NAME)


def _read_html():
    try:
        with open(_html_path(), "r", encoding="utf-8") as fh:
            return fh.read()
    except Exception:
        return None


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"


def _make_handler():
    class Handler(BaseHTTPRequestHandler):
        server_version = "ContextTurboDashboard/" + VERSION

        def log_message(self, fmt, *args):  # keep hooks / terminals quiet
            return

        def _send(self, code, body, content_type):
            data = body if isinstance(body, bytes) else str(body).encode("utf-8")
            try:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            except Exception:
                pass

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ("/", "/index.html"):
                html = _read_html()
                if html is None:
                    self._send(500, "dashboard.html missing", "text/plain; charset=utf-8")
                else:
                    self._send(200, html, "text/html; charset=utf-8")
                return
            if path == "/api/stats":
                try:
                    payload = json.dumps(build_stats(), ensure_ascii=False)
                except Exception as exc:
                    self._json(500, {"error": str(exc)})
                    return
                self._send(200, payload, "application/json; charset=utf-8")
                return
            if path == "/api/health":
                self._json(
                    200,
                    {"ok": True, "app": APP_ID, "version": VERSION, "store_dir": data_dir()},
                )
                return
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            self._json(404, {"error": "not found"})

        def do_POST(self):
            path = urlsplit(self.path).path
            if path == "/api/refresh":
                try:
                    payload = json.dumps(build_stats(), ensure_ascii=False)
                except Exception as exc:
                    self._json(500, {"error": str(exc)})
                    return
                self._send(200, payload, "application/json; charset=utf-8")
                return
            self._json(404, {"error": "not found"})

    return Handler


def _make_server(host, port):
    return _Server((host, int(port)), _make_handler())


def _serve_forever(host, port, daemon_mode=False):
    try:
        srv = _make_server(host, port)
    except Exception as exc:
        if not daemon_mode:
            print("[context-turbo] cannot bind {}:{} ({})".format(host, port, exc), file=sys.stderr)
        return 1
    if daemon_mode:
        write_state(
            {
                "app": APP_ID,
                "pid": os.getpid(),
                "host": host,
                "port": int(port),
                "version": VERSION,
                "started": utc_now(),
            }
        )
    else:
        print("[context-turbo] dashboard: {}  (store: {})".format(_url(host, port), data_dir()))

    def _cleanup(*_args):
        try:
            srv.shutdown()
        except Exception:
            pass

    for sig_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, lambda *_a: _cleanup())
            except Exception:
                pass
    try:
        srv.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    except Exception:
        pass
    finally:
        if daemon_mode:
            st = read_state()
            if str(st.get("pid")) == str(os.getpid()):
                clear_state()
        try:
            srv.server_close()
        except Exception:
            pass
    return 0


# ── CLI ────────────────────────────────────────────────────────────────────
def main(argv=None):
    parser = argparse.ArgumentParser(description="Context Turbo stats dashboard")
    parser.add_argument("--host", default=None, help="bind host (default 127.0.0.1, localhost only)")
    parser.add_argument("--port", type=int, default=None, help="bind port (default 8765)")
    parser.add_argument("--open", dest="open_browser", action="store_true", help="ensure server and open the browser")
    parser.add_argument("--ensure", action="store_true", help="ensure background server and print its URL")
    parser.add_argument("--daemon", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--stop", action="store_true", help="stop the background server")
    parser.add_argument("--json", action="store_true", help="print stats JSON once and exit")
    parser.add_argument("--dir", action="store_true", help="print the resolved store dir and exit")
    args = parser.parse_args(argv)

    if args.dir:
        print(data_dir())
        return 0
    if args.json:
        print(json.dumps(build_stats(), ensure_ascii=False, indent=2))
        return 0
    if args.stop:
        stopped = stop_server()
        print("[context-turbo] dashboard stopped" if stopped else "[context-turbo] no dashboard running")
        return 0

    host = args.host or DEFAULT_HOST
    if args.ensure:
        url = ensure_server(host, args.port)
        if url:
            print(url)
            return 0
        return 1
    if args.open_browser:
        url = ensure_server(host, args.port)
        if not url:
            print("[context-turbo] failed to start dashboard", file=sys.stderr)
            return 1
        try:
            webbrowser.open(url)
        except Exception:
            pass
        print(url)
        return 0
    if args.daemon:
        port = args.port or find_free_port(host, default_port())
        if not port:
            return 1
        return _serve_forever(host, port, daemon_mode=True)

    port = args.port or default_port()
    return _serve_forever(host, port, daemon_mode=False)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)