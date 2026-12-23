#!/usr/bin/env python3
"""Start, stop, inspect, and sync the Kaggle Qwen3.8-27B abliterated API."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KAGGLE_DIR = PROJECT_ROOT / "kaggle"
STATE_DIR = PROJECT_ROOT / ".qwen38ctl"
STATE_FILE = STATE_DIR / "state.json"
WATCH_LOG = STATE_DIR / "watch.log"
KERNEL_LOG = STATE_DIR / "kernel.log"
WATCH_PID_FILE = STATE_DIR / "watch.pid"

SLUG = "aaravjuneja/qwen38-abliterated-api"
NOTEBOOK_URL = "https://www.kaggle.com/code/aaravjuneja/qwen38-abliterated-api"
ACCELERATOR = "NvidiaTeslaT4"
TIMEOUT_SECONDS = 21600

OPENCODE_CONFIG = Path.home() / ".config/opencode/opencode.json"
TOKEN_FILE = Path.home() / ".config/opencode/kaggle-token"
PROVIDER_NAME = "kaggle"
MODEL_KEY = "qwen38-27b-abliterated"
MODEL_ID = "qwen3.8-27b-abliterated:latest"

ACTIVE_STATUSES = {"QUEUED", "RUNNING", "CANCEL_REQUESTED", "NEW_SCRIPT"}
TERMINAL_STATUSES = {"COMPLETE", "ERROR", "CANCEL_ACKNOWLEDGED"}
URL_RE = re.compile(r"https://[a-z0-9-]+\.[a-z0-9]+\.opentunnel\.xyz")
OPENTUNNEL_RE = re.compile(r"https://[a-z0-9-]+\.[a-z0-9]+\.opentunnel\.xyz")
READY_RE = re.compile(r"^READY\s+(https://\S+)", re.M)
TUNNEL_URL_RE = re.compile(r"TUNNEL_URL=(https://\S+)")


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_state_dir() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(**updates) -> dict:
    ensure_state_dir()
    state = load_state()
    state.update(updates)
    state["updated_at"] = iso_now()
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    os.replace(tmp, STATE_FILE)
    return state


def run(cmd: list[str], *, timeout: float | None = None, check: bool = False) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode != 0:
        detail = (result.stdout + result.stderr).strip()
        raise RuntimeError(f"{' '.join(cmd)} failed ({result.returncode}): {detail[-1200:]}")
    return result


def kaggle_status() -> str | None:
    result = run(["kaggle", "kernels", "status", SLUG], timeout=60)
    output = (result.stdout + "\n" + result.stderr).strip()
    match = re.search(r"KernelWorkerStatus\.([A-Z_]+)", output)
    if match:
        return match.group(1)
    for line in reversed(output.splitlines()):
        line = line.strip()
        if line:
            return line
    return None


def is_active(status: str | None) -> bool:
    return bool(status) and status in ACTIVE_STATUSES


def watcher_pid() -> int | None:
    try:
        pid = int(WATCH_PID_FILE.read_text().strip())
    except (FileNotFoundError, ValueError):
        return None
    try:
        os.kill(pid, 0)
    except OSError:
        return None
    return pid


def ensure_watcher() -> int:
    pid = watcher_pid()
    if pid:
        print(f"Watcher already running (pid {pid}). Log: {WATCH_LOG}")
        return pid
    ensure_state_dir()
    log_handle = open(WATCH_LOG, "a")
    proc = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "_watch"],
        stdin=subprocess.DEVNULL,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    log_handle.close()
    WATCH_PID_FILE.write_text(str(proc.pid))
    print(f"Started watcher (pid {proc.pid}). Log: {WATCH_LOG}")
    return proc.pid


def render_provider_block(url: str) -> str:
    base_url = url.rstrip("/") + "/v1"
    return f'''    "{PROVIDER_NAME}": {{
      "name": "Kaggle",
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {{
        "apiKey": "{{file:~/.config/opencode/kaggle-token}}",
        "baseURL": "{base_url}",
        "timeout": false
      }},
      "models": {{
        "{MODEL_KEY}": {{
          "name": "Qwen3.8 27B Abliterated",
          "modelID": "{MODEL_ID}",
          "limit": {{ "context": 196608, "output": 16384 }},
          "capabilities": {{
            "tools": true,
            "input": ["text"],
            "output": ["text"],
            "reasoning": {{ "supported": true, "toggle": true, "effort": ["low", "medium", "xhigh"] }}
          }},
          "compatibility": {{ "reasoningField": "reasoning" }},
          "variants": [
            {{ "id": "none", "settings": {{ "reasoningEffort": "none" }} }},
            {{ "id": "low", "settings": {{ "reasoningEffort": "low" }} }},
            {{ "id": "medium", "settings": {{ "reasoningEffort": "medium" }} }},
            {{ "id": "xhigh", "settings": {{ "reasoningEffort": "xhigh" }} }}
          ]
        }}
      }}
    }}'''


def scan_string_end(text: str, start: int) -> int:
    i = start + 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == '"':
            return i + 1
        i += 1
    raise ValueError("unterminated string")


def find_object_end(text: str, start_brace: int) -> int:
    depth = 0
    i = start_brace
    while i < len(text):
        ch = text[i]
        if ch == '"':
            i = scan_string_end(text, i)
            continue
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("unterminated object")


def find_provider_span(text: str, name: str = PROVIDER_NAME) -> tuple[int, int] | None:
    match = re.search(r'"providers"\s*:\s*\{', text)
    if not match:
        raise ValueError('no "providers" object in OpenCode config')
    providers_brace = match.end() - 1
    i = providers_brace + 1
    depth = 1
    while i < len(text):
        ch = text[i]
        if ch == '"':
            str_start = i
            str_end = scan_string_end(text, i)
            key = text[str_start + 1 : str_end - 1]
            if depth == 1 and key == name:
                j = str_end
                while j < len(text) and text[j].isspace():
                    j += 1
                if j < len(text) and text[j] == ":":
                    k = j + 1
                    while k < len(text) and text[k].isspace():
                        k += 1
                    if k < len(text) and text[k] == "{":
                        obj_end = find_object_end(text, k)
                        return str_start, obj_end + 1
            i = str_end
            continue
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        i += 1
    return None


def replace_provider_in_text(text: str, block: str) -> str:
    span = find_provider_span(text)
    if span:
        start, end = span
        line_start = text.rfind("\n", 0, start) + 1
        return text[:line_start] + block + text[end:]

    match = re.search(r'"providers"\s*:\s*\{', text)
    if not match:
        raise ValueError('no "providers" object in OpenCode config')
    insert_at = match.end()
    newline = text.find("\n", insert_at)
    if newline == -1:
        raise ValueError("providers object is not multi-line")
    insert_at = newline + 1
    return text[:insert_at] + block + ",\n" + text[insert_at:]


def remove_provider_from_text(text: str) -> tuple[str, bool]:
    span = find_provider_span(text)
    if not span:
        return text, False
    start, end = span
    line_start = text.rfind("\n", 0, start) + 1
    after = end
    while after < len(text) and text[after] in " \t":
        after += 1
    if after < len(text) and text[after] == ",":
        after += 1
        while after < len(text) and text[after] in " \t":
            after += 1
        if after < len(text) and text[after] == "\n":
            after += 1
        return text[:line_start] + text[after:], True

    before = line_start
    j = before - 1
    while j >= 0 and text[j] in " \t\r\n":
        j -= 1
    if j >= 0 and text[j] == ",":
        return _remove_comma_and_block(text, j, line_start, end), True
    return text[:line_start] + text[end:], True


def _remove_comma_and_block(text: str, comma_index: int, line_start: int, end: int) -> str:
    tail = end
    if tail < len(text) and text[tail] == "\n":
        tail += 1
    return text[:comma_index] + text[tail:]


def reload_opencode() -> bool:
    result = run(["opencode", "reload"], timeout=60)
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        print(f"opencode reload failed ({result.returncode}): {output[-800:]}")
        return False
    if output:
        print(f"opencode reload: {output[-800:]}")
    else:
        print("opencode reload: ok")
    return True


def configure_opencode(url: str) -> bool:
    if not URL_RE.fullmatch(url.rstrip("/")):
        raise ValueError(f"unexpected tunnel URL: {url}")
    text = OPENCODE_CONFIG.read_text()
    block = render_provider_block(url)
    new_text = replace_provider_in_text(text, block)
    json.loads(new_text)
    tmp = OPENCODE_CONFIG.with_suffix(".tmp")
    tmp.write_text(new_text)
    os.chmod(tmp, OPENCODE_CONFIG.stat().st_mode & 0o777)
    os.replace(tmp, OPENCODE_CONFIG)
    save_state(tunnel_url=url.rstrip("/"), ready=True, provider_url=url.rstrip("/") + "/v1")
    print(f"Updated OpenCode provider baseURL: {url.rstrip('/')}/v1")
    return reload_opencode()


def remove_opencode_provider() -> bool:
    text = OPENCODE_CONFIG.read_text()
    new_text, removed = remove_provider_from_text(text)
    if not removed:
        print("OpenCode provider already absent.")
        return True
    json.loads(new_text)
    tmp = OPENCODE_CONFIG.with_suffix(".tmp")
    tmp.write_text(new_text)
    os.chmod(tmp, OPENCODE_CONFIG.stat().st_mode & 0o777)
    os.replace(tmp, OPENCODE_CONFIG)
    print(f"Removed OpenCode provider '{PROVIDER_NAME}'.")
    save_state(provider_url=None)
    return reload_opencode()


def provider_base_url() -> str | None:
    try:
        text = OPENCODE_CONFIG.read_text()
        data = json.loads(text)
        return (
            data.get("providers", {})
            .get(PROVIDER_NAME, {})
            .get("settings", {})
            .get("baseURL")
        )
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def check_health(url: str) -> tuple[int | None, str]:
    try:
        token = TOKEN_FILE.read_text().strip()
    except FileNotFoundError:
        return None, "missing token file"
    request = urllib.request.Request(
        url.rstrip("/") + "/api/version",
        headers={"Authorization": f"Bearer {token}"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=15) as response:
            return response.status, response.read().decode(errors="replace")[:160]
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode(errors="replace")[:160]
        except Exception:
            body = ""
        return exc.code, body
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def find_latest_ready_url() -> str | None:
    for path in (KERNEL_LOG, Path("/tmp/opencode/qwen38-logs.txt")):
        try:
            text = path.read_text(errors="replace")
        except FileNotFoundError:
            continue
        ready = list(READY_RE.finditer(text))
        if ready:
            return ready[-1].group(1)
        tunnel = list(TUNNEL_URL_RE.finditer(text))
        if tunnel:
            return tunnel[-1].group(1)
    result = run(["kaggle", "kernels", "logs", SLUG], timeout=120)
    text = (result.stdout or "") + "\n" + (result.stderr or "")
    ready = list(READY_RE.finditer(text))
    if ready:
        return ready[-1].group(1)
    tunnel = list(TUNNEL_URL_RE.finditer(text))
    if tunnel:
        return tunnel[-1].group(1)
    return None


def build_notebook() -> None:
    result = run([sys.executable, str(KAGGLE_DIR / "build_notebook.py")], timeout=60)
    print((result.stdout + result.stderr).strip())
    if result.returncode != 0:
        raise RuntimeError("build_notebook.py failed")


def cmd_start(args: argparse.Namespace) -> int:
    status = kaggle_status()
    if status is None:
        print("Could not determine current Kaggle kernel status.", file=sys.stderr)
        return 1
    if is_active(status):
        state = load_state()
        print(f"Kernel is already active: {status}")
        if state.get("ready") and status == "RUNNING":
            print(f"Already configured at {state.get('provider_url') or state.get('tunnel_url')}")
            return 0
        save_state(status=status)
        if args.wait:
            return cmd_watch(args)
        ensure_watcher()
        return 0

    build_notebook()
    result = run(
        [
            "kaggle",
            "kernels",
            "push",
            "-p",
            str(KAGGLE_DIR),
            "--accelerator",
            ACCELERATOR,
            "--timeout",
            str(TIMEOUT_SECONDS),
        ],
        timeout=120,
    )
    print((result.stdout + result.stderr).strip())
    if result.returncode != 0:
        return result.returncode
    save_state(status="QUEUED", ready=False, tunnel_url=None, provider_url=None)
    if args.wait:
        return cmd_watch(args)
    ensure_watcher()
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    wait_limit = getattr(args, "wait_limit", None) or 4 * 3600
    start = time.time()
    last_status: str | None = None
    proc: subprocess.Popen | None = None
    log_handle = None
    last_size = 0
    ensure_state_dir()

    while time.time() - start < wait_limit:
        status = kaggle_status()
        if status != last_status:
            print(f"[{int(time.time() - start)}s] {status}", flush=True)
            last_status = status
            save_state(status=status)

        if status == "RUNNING":
            if proc is None or proc.poll() is not None:
                KERNEL_LOG.write_text("")
                log_handle = open(KERNEL_LOG, "w")
                proc = subprocess.Popen(
                    ["kaggle", "kernels", "logs", "-f", SLUG],
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                )
                last_size = 0
            try:
                text = KERNEL_LOG.read_text(errors="replace")
            except FileNotFoundError:
                text = ""
            if len(text) > last_size:
                print(text[last_size:], end="", flush=True)
                last_size = len(text)
            ready = list(READY_RE.finditer(text))
            if ready:
                url = ready[-1].group(1)
                print("\n=== READY ===", flush=True)
                save_state(tunnel_url=url, ready=True, status="READY")
                configure_opencode(url)
                break
            if "Traceback" in text:
                print("\n=== TRACEBACK ===", flush=True)
                save_state(status="ERROR", ready=False)
                break
        elif status in TERMINAL_STATUSES or (status and status.startswith("KernelWorkerStatus.") and status not in ACTIVE_STATUSES):
            print(f"terminal status: {status}", flush=True)
            save_state(status=status, ready=False)
            break
        time.sleep(15)
    else:
        print("watcher timeout", flush=True)

    if proc and proc.poll() is None:
        proc.terminate()
    if log_handle:
        log_handle.close()
    return 0


def browse_connected() -> bool:
    result = run(["browse", "status", "--json"], timeout=20)
    if result.returncode != 0:
        return False
    try:
        status = json.loads(result.stdout)
    except json.JSONDecodeError:
        return False
    if not status.get("connected"):
        return False
    browsers = status.get("extension", {}).get("browsers", [])
    return any(browser.get("connected") for browser in browsers)


def ensure_browse_connected(timeout: float = 45) -> tuple[bool, bool]:
    if browse_connected():
        return True, False
    brave = shutil.which("brave-browser-stable") or shutil.which("brave") or "/usr/bin/brave-browser-stable"
    if not Path(brave).exists():
        return False, False
    print("Starting Brave to use the Kaggle web session...")
    subprocess.Popen(
        [brave],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(1)
        if browse_connected():
            return True, True
    return False, False


def close_brave_started_by_tool() -> None:
    subprocess.run(
        ["pkill", "-TERM", "-f", "^/opt/brave.com/brave/brave"],
        capture_output=True,
        text=True,
    )


def cancel_via_browser(dry_run: bool = False, author: str = "aaravjuneja", slug: str = "qwen38-abliterated-api") -> dict:
    connected, started_browser = ensure_browse_connected()
    if not connected:
        return {"error": "no connected browser; could not start Brave with the Kaggle login"}
    tab_id = "kaggle-control"
    dry_run_js = "true" if dry_run else "false"
    js = r"""
(async () => {
  const dryRun = __DRY_RUN__;
  const rawCookie = document.cookie.split('; ').find(x => x.startsWith('XSRF-TOKEN=')) || '';
  const csrf = decodeURIComponent(rawCookie.slice('XSRF-TOKEN='.length));
  const headers = {
    'content-type': 'application/json',
    'accept': 'application/json',
    'x-xsrf-token': csrf,
  };
  let res = await fetch('/api/i/kernels.LegacyKernelsService/GetKernelViewModel', {
    method: 'POST',
    headers,
    body: JSON.stringify({
      authorUserName: '__AUTHOR__',
      kernelSlug: '__SLUG__',
      kernelVersionId: 0,
    }),
  });
  let text = await res.text();
  if (!res.ok) return { stage: 'view', status: res.status, text: text.slice(0, 600) };
  let view;
  try { view = JSON.parse(text); } catch (e) { return { stage: 'view', error: 'invalid JSON', text: text.slice(0, 400) }; }
  const run = view.kernelRun || {};
  const sessionId = run.id || (view.kernel && view.kernel.mostRecentRunId);
  if (!sessionId) return { stage: 'view', error: 'no session id in view model' };
  if (dryRun) {
    return {
      stage: 'view',
      sessionId,
      versionNumber: run.kernelVersionNumber,
      title: run.title,
    };
  }
  res = await fetch('/api/i/kernels.KernelsService/CancelKernelSession', {
    method: 'POST',
    headers,
    body: JSON.stringify({ kernelSessionId: sessionId }),
  });
  text = await res.text();
  return {
    stage: 'cancel',
    sessionId,
    versionNumber: run.kernelVersionNumber,
    status: res.status,
    text: text.slice(0, 800),
  };
})()
"""
    js = js.replace("__DRY_RUN__", dry_run_js).replace("__AUTHOR__", author).replace("__SLUG__", slug)
    try:
        tab = run(
            [
                "browse",
                "tabs",
                "new",
                "--id",
                tab_id,
                "--url",
                NOTEBOOK_URL,
                "--keepOpen",
            ],
            timeout=90,
        )
        if tab.returncode != 0:
            return {"error": f"browse tabs new failed: {(tab.stdout + tab.stderr).strip()[-600:]}"}
        result = run(["browse", "eval", tab_id, js], timeout=90)
        if result.returncode != 0:
            return {"error": f"browse eval failed: {(result.stdout + result.stderr).strip()[-600:]}"}
        output = result.stdout.strip()
        try:
            return json.loads(output)
        except json.JSONDecodeError:
            return {"error": "invalid browse eval output", "raw": output[-600:]}
    finally:
        run(["browse", "tabs", "close", "--tab", tab_id], timeout=30)
        if started_browser:
            close_brave_started_by_tool()


def cmd_stop(args: argparse.Namespace) -> int:
    status = kaggle_status()
    if status is None:
        print("Could not determine current Kaggle kernel status.", file=sys.stderr)
        return 1
    if not is_active(status):
        print(f"Kernel is not active: {status}")
        if provider_base_url():
            remove_opencode_provider()
        save_state(status=status, ready=False, tunnel_url=None)
        return 0

    if args.dry_run:
        result = cancel_via_browser(dry_run=True)
    else:
        print(f"Stopping active kernel session (status {status})...")
        result = cancel_via_browser()
    if result.get("error"):
        print(f"Stop failed: {result['error']}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    if args.dry_run:
        return 0
    if result.get("stage") != "cancel" or result.get("status") not in (200, 204, 0):
        print("Stop request was not accepted.", file=sys.stderr)
        return 1

    final_status = status
    deadline = time.time() + 120
    while time.time() < deadline:
        time.sleep(3)
        final_status = kaggle_status() or final_status
        print(f"Kernel status: {final_status}")
        if not is_active(final_status):
            break

    save_state(status=final_status, ready=False, tunnel_url=None)
    if provider_base_url():
        remove_opencode_provider()
    if is_active(final_status):
        print(f"Cancel requested, kernel still reports {final_status}.", file=sys.stderr)
        return 1
    print("Session stopped.")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    url = args.url
    if not url:
        state = load_state()
        url = state.get("tunnel_url")
    if not url:
        url = find_latest_ready_url()
    if not url:
        print("No tunnel URL found in state or logs.", file=sys.stderr)
        return 1
    if not URL_RE.fullmatch(url.rstrip("/")):
        print(f"Unexpected tunnel URL: {url}", file=sys.stderr)
        return 1
    health_status, health_body = check_health(url)
    print(f"Tunnel check: {health_status} {health_body}")
    if health_status != 200:
        print("Tunnel is not healthy; refusing to configure OpenCode.", file=sys.stderr)
        return 1
    return 0 if configure_opencode(url) else 1


def cmd_status(args: argparse.Namespace) -> int:
    status = kaggle_status()
    state = load_state()
    url = state.get("tunnel_url") or ""
    base_url = provider_base_url()
    if not url and base_url:
        url = base_url.removesuffix("/v1")
    print(f"Kernel: {SLUG}")
    print(f"Status: {status}")
    print(f"Tunnel: {url or 'none'}")
    print(f"OpenCode provider: {'configured at ' + base_url if base_url else 'not configured'}")
    pid = watcher_pid()
    print(f"Watcher: {'pid ' + str(pid) if pid else 'not running'}")
    if pid:
        print(f"Watcher log: {WATCH_LOG}")
    if url and is_active(status):
        health_status, health_body = check_health(url)
        print(f"Health: {health_status} {health_body}")
    return 0


def cmd_logs(args: argparse.Namespace) -> int:
    lines = args.lines
    if WATCH_LOG.exists():
        content = WATCH_LOG.read_text(errors="replace").splitlines()
        print("\n".join(content[-lines:]))
        return 0
    if KERNEL_LOG.exists():
        content = KERNEL_LOG.read_text(errors="replace").splitlines()
        print("\n".join(content[-lines:]))
        return 0
    result = run(["kaggle", "kernels", "logs", SLUG], timeout=120)
    content = (result.stdout + result.stderr).splitlines()
    print("\n".join(content[-lines:]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start", help="push/run the Kaggle notebook and wait for readiness")
    start.add_argument("--wait", action="store_true", help="watch logs in the foreground until READY or failure")
    start.add_argument("--wait-limit", type=int, default=None, help="max seconds to wait with --wait")
    start.set_defaults(func=cmd_start)

    stop = sub.add_parser("stop", help="cancel the active Kaggle session via the web session API")
    stop.add_argument("--dry-run", action="store_true", help="look up the session id without cancelling")
    stop.set_defaults(func=cmd_stop)

    status = sub.add_parser("status", help="show kernel status, tunnel, health, and provider state")
    status.set_defaults(func=cmd_status)

    sync = sub.add_parser("sync", help="set the OpenCode provider URL from the latest tunnel and reload")
    sync.add_argument("url", nargs="?", help="tunnel base URL (defaults to state or latest READY log line)")
    sync.set_defaults(func=cmd_sync)

    logs = sub.add_parser("logs", help="show recent watcher or kernel logs")
    logs.add_argument("-n", "--lines", type=int, default=80)
    logs.set_defaults(func=cmd_logs)

    wait = sub.add_parser("wait", help="watch the current session in the foreground until READY")
    wait.add_argument("--wait-limit", type=int, default=None)
    wait.set_defaults(func=cmd_watch)

    internal_watch = sub.add_parser("_watch", help=argparse.SUPPRESS)
    internal_watch.add_argument("--wait-limit", type=int, default=None)
    internal_watch.set_defaults(func=cmd_watch)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
