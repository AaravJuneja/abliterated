"""Kaggle backend for abliteratedctl."""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import catalog
from .notebook_template import build_notebook
from .opencode_config import configure_provider, provider_base_url, remove_provider
from .time_limits import resolve_time_limits
from .util import (
    DATA_DIR,
    STATE_DIR,
    expand_path,
    info,
    iso_now,
    load_state,
    parse_duration,
    parse_slug,
    resolve_kaggle_slug,
    run,
    save_state,
    warn,
)

ACTIVE_STATUSES = {"QUEUED", "RUNNING", "CANCEL_REQUESTED", "NEW_SCRIPT"}
TERMINAL_STATUSES = {"COMPLETE", "ERROR", "CANCEL_ACKNOWLEDGED"}
READY_RE = re.compile(r"^READY\s+(https://\S+)", re.M)
TUNNEL_URL_RE = re.compile(r"TUNNEL_URL=(https://\S+)")
URL_RE = re.compile(r"https://[a-z0-9-]+\.[a-z0-9]+\.opentunnel\.xyz")
KERNEL_LOG = STATE_DIR / "kaggle_kernel.log"
WATCH_LOG = STATE_DIR / "kaggle_watch.log"
WATCH_PID_FILE = STATE_DIR / "kaggle_watch.pid"


def runtime_kaggle_dir(cfg: dict) -> Path:
    workdir = (cfg.get("kaggle") or {}).get("workdir")
    if workdir:
        return expand_path(workdir)
    return DATA_DIR / "kaggle"


def kaggle_status(slug: str) -> str | None:
    result = run(["kaggle", "kernels", "status", slug], timeout=60)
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


def ensure_token(cfg: dict) -> str:
    token_file = expand_path(cfg["opencode"].get("kaggle_token_file", "~/.config/opencode/kaggle-token"))
    if token_file.exists() and token_file.read_text().strip():
        return token_file.read_text().strip()
    token = secrets.token_urlsafe(32)
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(token)
    token_file.chmod(0o600)
    print(f"Wrote new proxy token to {token_file}", flush=True)
    return token


def check_health(url: str, cfg: dict) -> tuple[int | None, str]:
    try:
        token = expand_path(cfg["opencode"].get("kaggle_token_file", "~/.config/opencode/kaggle-token")).read_text().strip()
    except FileNotFoundError:
        return None, "missing token file"
    request = urllib.request.Request(url.rstrip("/") + "/api/version", headers={"Authorization": f"Bearer {token}"})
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


def resolve_active_alias(model: dict, use_mtp: bool) -> tuple[str, str | None, str]:
    alias = model["ollama_alias"]
    alias_mtp = model.get("ollama_alias_mtp") if model.get("supports_mtp") else None
    if use_mtp and alias_mtp:
        return alias, alias_mtp, alias_mtp
    return alias, alias_mtp, alias


def write_kaggle_files(
    cfg: dict,
    model: dict,
    *,
    slug: str,
    token: str,
    context: int,
    alias: str,
    alias_mtp: str | None,
    use_mtp: bool,
) -> Path:
    workdir = runtime_kaggle_dir(cfg)
    workdir.mkdir(parents=True, exist_ok=True)
    kcfg = cfg.get("kaggle") or {}
    nb = build_notebook(
        model,
        token=token,
        context=context,
        alias=alias,
        alias_mtp=alias_mtp,
        use_mtp=use_mtp,
        idle_limit=int(kcfg.get("idle_limit_seconds", 1800)),
        max_runtime=int(kcfg.get("max_runtime_seconds", 42300)),
        proxy_port=8080,
    )
    code_file = "qwen38_server.ipynb"
    (workdir / code_file).write_text(json.dumps(nb, indent=1))
    metadata = {
        "id": slug,
        "title": kcfg.get("kernel_title") or model["name"] + " API",
        "code_file": code_file,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    (workdir / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return workdir


def ensure_watcher() -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    pid = watcher_pid()
    if pid:
        print(f"Watcher already running (pid {pid}). Log: {WATCH_LOG}", flush=True)
        return pid
    log_handle = open(WATCH_LOG, "a")
    child_env = os.environ.copy()
    package_root = str(Path(__file__).resolve().parent.parent)
    existing = child_env.get("PYTHONPATH")
    child_env["PYTHONPATH"] = package_root + ((os.pathsep + existing) if existing else "")
    proc = subprocess.Popen(
        [sys.executable, "-m", "abliteratedctl", "_watch"],
        env=child_env,
        stdin=subprocess.DEVNULL,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    log_handle.close()
    WATCH_PID_FILE.write_text(str(proc.pid))
    print(f"Started watcher (pid {proc.pid}). Log: {WATCH_LOG}", flush=True)
    return proc.pid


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


def cmd_start(cfg: dict, args) -> int:
    model_key = args.model or cfg.get("default_model") or catalog.DEFAULT_MODEL
    try:
        model = catalog.get_model(model_key)
    except KeyError as exc:
        warn(str(exc))
        return 1
    if "kaggle" not in (model.get("backends") or []):
        warn(f"model '{model['key']}' is not runnable on Kaggle 2x T4 in this catalog")
        return 1
    try:
        context = catalog.default_context_for(model, getattr(args, "context", None))
    except ValueError as exc:
        warn(str(exc))
        return 1
    use_mtp = getattr(args, "mtp", None)
    if use_mtp is None:
        use_mtp = bool(model.get("prefer_mtp"))
    if use_mtp and not model.get("supports_mtp"):
        warn(f"model '{model['key']}' has no MTP alias")
        return 1
    alias, alias_mtp, active_alias = resolve_active_alias(model, bool(use_mtp))
    try:
        slug = resolve_kaggle_slug(cfg)
    except RuntimeError as exc:
        warn(str(exc))
        return 1
    status = kaggle_status(slug)
    if is_active(status):
        state = load_state("kaggle")
        same = (
            state.get("backend") == "kaggle"
            and state.get("model") == model["key"]
            and int(state.get("context") or 0) == int(context)
            and bool(state.get("use_mtp", False)) == bool(use_mtp)
        )
        if same and state.get("ready"):
            print(f"Kernel is already active and ready: {status}")
            print(f"Configured at {state.get('provider_url') or state.get('tunnel_url')}")
            return 0
        if same and not getattr(args, "replace", False):
            print(f"Kernel is already active: {status}")
            save_state(backend="kaggle", status=status, slug=slug)
            if getattr(args, "wait", False):
                return cmd_watch(cfg, args)
            ensure_watcher()
            return 0
        if not getattr(args, "replace", False):
            warn(
                f"Kaggle kernel {slug} is active ({status}) with a different configuration. "
                "Use --replace to cancel it first, or stop then start."
            )
            return 1
        if not resolve_time_limits(cfg, "kaggle", args):
            return 1
        print("Cancelling the current Kaggle session before switching configuration...")
        res = cancel_via_browser(cfg, dry_run=False)
        if res.get("error"):
            warn(f"stop failed: {res['error']}")
            return 1
        if res.get("stage") != "cancel" or res.get("status") not in (200, 204, 0):
            warn("stop request was not accepted")
            return 1
        deadline = time.time() + 120
        while time.time() < deadline:
            time.sleep(3)
            status = kaggle_status(slug) or status
            if not is_active(status):
                break
        if is_active(status):
            warn(f"kernel still reports {status} after cancel")
            return 1
    elif not resolve_time_limits(cfg, "kaggle", args):
        return 1

    token = ensure_token(cfg)
    workdir = write_kaggle_files(
        cfg,
        model,
        slug=slug,
        token=token,
        context=context,
        alias=alias,
        alias_mtp=alias_mtp,
        use_mtp=bool(use_mtp),
    )
    kcfg = cfg.get("kaggle") or {}
    cmd = [
        "kaggle",
        "kernels",
        "push",
        "-p",
        str(workdir),
        "--accelerator",
        kcfg.get("accelerator", "NvidiaTeslaT4"),
        "--timeout",
        str(int(kcfg.get("timeout_seconds", 43200))),
    ]
    result = run(cmd, timeout=180)
    print((result.stdout + result.stderr).strip(), flush=True)
    if result.returncode != 0:
        return result.returncode
    save_state(
        backend="kaggle",
        status="QUEUED",
        ready=False,
        model=model["key"],
        context=context,
        use_mtp=bool(use_mtp),
        alias=alias,
        active_alias=active_alias,
        tunnel_url=None,
        provider_url=None,
        slug=slug,
        pushed_at=iso_now(),
    )
    if getattr(args, "wait", False):
        return cmd_watch(cfg, args)
    ensure_watcher()
    return 0


def find_latest_ready_url(cfg: dict) -> str | None:
    candidates = []
    state = load_state("kaggle")
    if state.get("tunnel_url"):
        candidates.append(state["tunnel_url"])
    for path in (
        STATE_DIR / "kaggle_kernel.log",
        Path.cwd() / ".qwen38ctl" / "kernel.log",
        Path("/tmp/opencode/qwen38-logs.txt"),
    ):
        try:
            text = path.read_text(errors="replace")
        except FileNotFoundError:
            continue
        ready = list(READY_RE.finditer(text))
        if ready:
            candidates.append(ready[-1].group(1))
            continue
        tunnel = list(TUNNEL_URL_RE.finditer(text))
        if tunnel:
            candidates.append(tunnel[-1].group(1))
    try:
        slug = resolve_kaggle_slug(cfg)
        result = run(["kaggle", "kernels", "logs", slug], timeout=120)
        text = (result.stdout or "") + "\n" + (result.stderr or "")
        ready = list(READY_RE.finditer(text))
        if ready:
            candidates.append(ready[-1].group(1))
        else:
            tunnel = list(TUNNEL_URL_RE.finditer(text))
            if tunnel:
                candidates.append(tunnel[-1].group(1))
    except Exception:
        pass
    for url in candidates:
        if url and URL_RE.fullmatch(url.rstrip("/")):
            return url.rstrip("/")
    return None


def find_legacy_tunnel_url() -> str | None:
    for path in (
        Path.cwd() / ".qwen38ctl" / "state.json",
        Path(__file__).resolve().parent.parent / ".qwen38ctl" / "state.json",
    ):
        try:
            data = json.loads(path.read_text())
            url = data.get("tunnel_url")
            if url:
                return url
        except Exception:
            pass
    return None


def cmd_watch(cfg: dict, args) -> int:
    state = load_state("kaggle")
    wait_limit = getattr(args, "wait_limit", None) or int((cfg.get("kaggle") or {}).get("scheduler_timeout_seconds", 7200))
    slug = state.get("slug")
    try:
        slug = resolve_kaggle_slug(cfg) or slug
    except RuntimeError as exc:
        if not slug:
            warn(str(exc))
            return 1
    if not slug:
        warn("no Kaggle slug configured")
        return 1
    start = time.time()
    last_status: str | None = None
    proc: subprocess.Popen | None = None
    log_handle = None
    last_size = 0
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    while time.time() - start < wait_limit:
        status = kaggle_status(slug)
        if status != last_status:
            print(f"[{int(time.time() - start)}s] {status}", flush=True)
            last_status = status
            save_state(backend="kaggle", status=status)
        if status == "RUNNING":
            if proc is None or proc.poll() is not None:
                KERNEL_LOG.write_text("")
                log_handle = open(KERNEL_LOG, "w")
                proc = subprocess.Popen(["kaggle", "kernels", "logs", "-f", slug], stdout=log_handle, stderr=subprocess.STDOUT)
                last_size = 0
            try:
                text = KERNEL_LOG.read_text(errors="replace")
            except FileNotFoundError:
                text = ""
            if len(text) > last_size:
                print(text[last_size:], end="", flush=True)
                last_size = len(text)
            ready = list(READY_RE.finditer(text))
            if not ready:
                tunnel = list(TUNNEL_URL_RE.finditer(text))
                if tunnel:
                    ready_url = tunnel[-1].group(1)
                else:
                    ready_url = None
            else:
                ready_url = ready[-1].group(1)
            if ready_url:
                print("\n=== READY ===", flush=True)
                state = load_state("kaggle")
                model_key = state.get("model") or cfg.get("default_model") or catalog.DEFAULT_MODEL
                model = catalog.get_model(model_key)
                context = int(state.get("context") or catalog.default_context_for(model))
                alias = state.get("active_alias") or model["ollama_alias"]
                save_state(backend="kaggle", tunnel_url=ready_url, ready=True, status="READY")
                configure_provider(
                    cfg,
                    backend="kaggle",
                    model=model,
                    base_url=ready_url,
                    model_id=alias,
                    context=context,
                )
                save_state(backend="kaggle", provider_url=ready_url.rstrip("/") + "/v1")
                break
            if "Traceback" in text:
                print("\n=== TRACEBACK ===", flush=True)
                save_state(backend="kaggle", status="ERROR", ready=False)
                break
        elif status in TERMINAL_STATUSES or (status and status.startswith("KernelWorkerStatus.") and status not in ACTIVE_STATUSES):
            print(f"terminal status: {status}", flush=True)
            save_state(backend="kaggle", status=status, ready=False)
            break
        time.sleep(15)
    else:
        print("watcher timeout", flush=True)

    if proc and proc.poll() is None:
        proc.terminate()
    if log_handle:
        log_handle.close()
    return 0


def tail_text(path: Path, lines: int = 20) -> str:
    try:
        content = path.read_text(errors="replace").splitlines()
    except FileNotFoundError:
        return ""
    return "\n".join(content[-lines:])


def cmd_track(cfg: dict, args) -> int:
    interval = max(1, int(getattr(args, "interval", 10) or 10))
    timeout_arg = getattr(args, "timeout", None)
    limit = None
    if timeout_arg is not None:
        try:
            limit = parse_duration(str(timeout_arg))
        except ValueError as exc:
            warn(f"invalid --timeout: {exc}")
            return 1
    started = time.time()
    last_snapshot = None
    last_heartbeat = 0.0
    print(f"[{time.strftime('%H:%M:%SZ', time.gmtime())}] tracker started interval={interval}s", flush=True)

    while True:
        state = load_state("kaggle")
        status = state.get("status")
        ready = bool(state.get("ready"))
        tunnel = state.get("tunnel_url")
        provider_url = state.get("provider_url")
        pid = watcher_pid()
        alive = pid is not None
        snapshot = (status, ready, tunnel, provider_url, pid, alive)
        stamp = time.strftime("%H:%M:%SZ", time.gmtime())

        if ready and tunnel and provider_url:
            print(f"[{stamp}] READY tunnel={tunnel} provider_url={provider_url}", flush=True)
            return 0

        if snapshot != last_snapshot:
            print(
                f"[{stamp}] status={status} ready={ready} tunnel={'set' if tunnel else 'none'} "
                f"watcher_pid={pid or 'none'} alive={alive}",
                flush=True,
            )
            last_snapshot = snapshot

        if status in TERMINAL_STATUSES or status == "ERROR":
            print(f"[{stamp}] FAILURE terminal status={status}", flush=True)
            log = tail_text(WATCH_LOG)
            if log:
                print("--- watcher log ---", flush=True)
                print(log, flush=True)
            return 1

        if not alive:
            print(f"[{stamp}] FAILURE watcher pid={pid or 'missing'} is not running", flush=True)
            log = tail_text(WATCH_LOG)
            if log:
                print("--- watcher log ---", flush=True)
                print(log, flush=True)
            return 1

        now = time.time()
        if now - last_heartbeat >= 300:
            print(
                f"[{stamp}] heartbeat elapsed={int(now - started)}s status={status} "
                f"watcher_pid={pid} alive={alive}",
                flush=True,
            )
            last_heartbeat = now
        if limit is not None and now - started >= limit:
            print(f"[{stamp}] tracker timeout after {limit}s", flush=True)
            return 1
        time.sleep(interval)


def cmd_status(cfg: dict, args) -> int:
    state = load_state("kaggle")
    backend = getattr(args, "backend", None) or state.get("backend") or cfg.get("default_backend", "kaggle")
    if backend != "kaggle":
        warn("status for local backend is handled by local backend")
        return 1
    slug = state.get("slug")
    try:
        slug = resolve_kaggle_slug(cfg) or slug
    except RuntimeError:
        pass
    status = kaggle_status(slug) if slug else None
    url = state.get("tunnel_url") or find_legacy_tunnel_url() or ""
    base_url = provider_base_url(cfg, "kaggle")
    if not url and base_url:
        url = base_url.removesuffix("/v1")
    print(f"Backend: kaggle")
    print(f"Kernel: {slug or 'unconfigured'}")
    print(f"Status: {status}")
    print(f"Model: {state.get('model') or cfg.get('default_model') or catalog.DEFAULT_MODEL}")
    print(f"Context: {state.get('context') or 'default'}")
    print(f"MTP: {bool(state.get('use_mtp', False))}")
    print(f"Tunnel: {url or 'none'}")
    print(f"OpenCode provider '{cfg['opencode'].get('kaggle_provider', 'kaggle')}': {'configured at ' + base_url if base_url else 'not configured'}")
    pid = watcher_pid()
    print(f"Watcher: {'pid ' + str(pid) if pid else 'not running'}")
    if pid:
        print(f"Watcher log: {WATCH_LOG}")
    if url and status and is_active(status):
        hstatus, hbody = check_health(url, cfg)
        print(f"Health: {hstatus} {hbody}")
    return 0


def cmd_sync(cfg: dict, args) -> int:
    state = load_state("kaggle")
    url = getattr(args, "url", None) or state.get("tunnel_url") or find_legacy_tunnel_url() or find_latest_ready_url(cfg)
    if not url:
        warn("No tunnel URL found in state or kernel logs.")
        return 1
    if not URL_RE.fullmatch(url.rstrip("/")):
        warn(f"Unexpected tunnel URL: {url}")
        return 1
    hstatus, hbody = check_health(url, cfg)
    print(f"Tunnel check: {hstatus} {hbody}", flush=True)
    if hstatus != 200:
        warn("Tunnel is not healthy; refusing to configure OpenCode.")
        return 1
    model_key = getattr(args, "model", None) or state.get("model") or cfg.get("default_model") or catalog.DEFAULT_MODEL
    model = catalog.get_model(model_key)
    context = int(state.get("context") or catalog.default_context_for(model))
    alias = state.get("active_alias") or model["ollama_alias"]
    ok = configure_provider(
        cfg,
        backend="kaggle",
        model=model,
        base_url=url.rstrip("/"),
        model_id=alias,
        context=context,
    )
    if ok:
        save_state(
            backend="kaggle",
            model=model["key"],
            context=context,
            alias=model["ollama_alias"],
            active_alias=alias,
            tunnel_url=url.rstrip("/"),
            provider_url=url.rstrip("/") + "/v1",
            ready=True,
        )
    return 0 if ok else 1


def cmd_logs(cfg: dict, args) -> int:
    lines = getattr(args, "lines", 80)
    for path in (WATCH_LOG, KERNEL_LOG):
        if path.exists():
            content = path.read_text(errors="replace").splitlines()
            print("\n".join(content[-lines:]))
            return 0
    slug = load_state("kaggle").get("slug")
    try:
        slug = resolve_kaggle_slug(cfg) or slug
    except RuntimeError as exc:
        if not slug:
            warn(str(exc))
            return 1
    if not slug:
        warn("no Kaggle slug configured")
        return 1
    result = run(["kaggle", "kernels", "logs", slug], timeout=120)
    content = (result.stdout + result.stderr).splitlines()
    print("\n".join(content[-lines:]))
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
    print("Starting Brave to use the Kaggle web session...", flush=True)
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
    subprocess.run(["pkill", "-TERM", "-f", "^/opt/brave.com/brave/brave"], capture_output=True, text=True)


def cancel_via_browser(cfg: dict, dry_run: bool = False) -> dict:
    slug = load_state("kaggle").get("slug")
    try:
        slug = resolve_kaggle_slug(cfg) or slug
    except RuntimeError as exc:
        if not slug:
            return {"error": str(exc)}
    author, kernel_slug = parse_slug(slug)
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
    js = js.replace("__DRY_RUN__", dry_run_js).replace("__AUTHOR__", author).replace("__SLUG__", kernel_slug)
    notebook_url = f"https://www.kaggle.com/code/{author}/{kernel_slug}"
    try:
        tab = run(
            ["browse", "tabs", "new", "--id", tab_id, "--url", notebook_url, "--keepOpen"],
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


def cmd_stop(cfg: dict, args) -> int:
    try:
        slug = load_state("kaggle").get("slug") or resolve_kaggle_slug(cfg)
    except RuntimeError as exc:
        warn(str(exc))
        return 1
    status = kaggle_status(slug)
    if status is None:
        warn("Could not determine Kaggle kernel status.")
        return 1
    if not is_active(status):
        print(f"Kernel is not active: {status}")
        if provider_base_url(cfg, "kaggle"):
            remove_provider(cfg, "kaggle")
        save_state(backend="kaggle", status=status, ready=False, tunnel_url=None, provider_url=None)
        return 0
    if getattr(args, "dry_run", False):
        result = cancel_via_browser(cfg, dry_run=True)
    else:
        print(f"Stopping active kernel session (status {status})...", flush=True)
        result = cancel_via_browser(cfg, dry_run=False)
    if result.get("error"):
        warn(f"Stop failed: {result['error']}")
        return 1
    print(json.dumps(result, indent=2), flush=True)
    if getattr(args, "dry_run", False):
        return 0
    if result.get("stage") != "cancel" or result.get("status") not in (200, 204, 0):
        warn("Stop request was not accepted.")
        return 1
    final_status = status
    deadline = time.time() + 120
    while time.time() < deadline:
        time.sleep(3)
        final_status = kaggle_status(slug) or final_status
        print(f"Kernel status: {final_status}", flush=True)
        if not is_active(final_status):
            break
    save_state(backend="kaggle", status=final_status, ready=False, tunnel_url=None, provider_url=None)
    if provider_base_url(cfg, "kaggle"):
        remove_provider(cfg, "kaggle")
    if is_active(final_status):
        warn(f"Cancel requested, kernel still reports {final_status}.")
        return 1
    print("Session stopped.")
    return 0
