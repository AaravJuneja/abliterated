"""Local PC backend for abliteratedctl."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import catalog
from .opencode_config import configure_provider, provider_base_url, remove_provider
from .time_limits import resolve_time_limits
from .util import (
    STATE_DIR,
    expand_path,
    info,
    iso_now,
    load_state,
    run,
    save_state,
    warn,
)

LOCAL_PID_FILE = STATE_DIR / "local_ollama.pid"
LOCAL_LOG_FILE = STATE_DIR / "local_ollama.log"
LOCAL_MODELS_DIR = STATE_DIR / "local_modelfiles"


def local_base_url(cfg: dict) -> str:
    lcfg = cfg.get("local") or {}
    host = lcfg.get("host", "127.0.0.1")
    port = int(lcfg.get("port", 11435))
    return f"http://{host}:{port}"


def local_ollama_env(cfg: dict, model: dict, context: int, engine_overrides: dict | None = None) -> dict[str, str]:
    lcfg = cfg.get("local") or {}
    env = os.environ.copy()
    env.update(
        {
            "OLLAMA_HOST": f"{lcfg.get('host', '127.0.0.1')}:{int(lcfg.get('port', 11435))}",
            "OLLAMA_MODELS": str(expand_path(lcfg.get("models_dir", "~/.ollama/models"))),
            "OLLAMA_CONTEXT_LENGTH": str(context),
            "OLLAMA_KV_CACHE_TYPE": "q8_0",
            "OLLAMA_FLASH_ATTENTION": "1",
            "OLLAMA_NUM_PARALLEL": "1",
            "OLLAMA_MAX_LOADED_MODELS": "1",
            "OLLAMA_KEEP_ALIVE": str(lcfg.get("keep_alive", "-1")),
        }
    )
    engine = dict((model.get("engine") or {}).get("local") or {})
    for key, value in (engine.get("env") or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = str(value)
    if engine_overrides:
        for key, value in engine_overrides.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = str(value)
    return env


def read_pid() -> int | None:
    try:
        pid = int(LOCAL_PID_FILE.read_text().strip())
    except (FileNotFoundError, ValueError):
        return None
    return pid


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop_local_server() -> None:
    pid = read_pid()
    if pid_alive(pid):
        try:
            os.killpg(pid, signal.SIGTERM)
        except Exception:
            try:
                os.kill(pid, signal.SIGTERM)
            except Exception:
                pass
        deadline = time.time() + 15
        while time.time() < deadline and pid_alive(pid):
            time.sleep(0.3)
        if pid_alive(pid):
            try:
                os.killpg(pid, signal.SIGKILL)
            except Exception:
                try:
                    os.kill(pid, signal.SIGKILL)
                except Exception:
                    pass
            time.sleep(0.5)
    try:
        LOCAL_PID_FILE.unlink()
    except FileNotFoundError:
        pass


def http_json(url: str, payload: dict | None = None, timeout: float = 30) -> tuple[int, dict | str]:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(body)
            except json.JSONDecodeError:
                return r.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, body
    except Exception as exc:
        return 0, f"{type(exc).__name__}: {exc}"


def start_local_server(cfg: dict, model: dict, context: int) -> int:
    stop_local_server()
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    env = local_ollama_env(cfg, model, context)
    Path(env["OLLAMA_MODELS"]).mkdir(parents=True, exist_ok=True)
    log_handle = open(LOCAL_LOG_FILE, "a")
    log_handle.write(f"\n=== local ollama start {time.strftime('%Y-%m-%d %H:%M:%S')} model={model['key']} context={context} ===\n")
    log_handle.flush()
    ollama_bin = (cfg.get("local") or {}).get("ollama_bin", "ollama")
    proc = subprocess.Popen(
        [ollama_bin, "serve"],
        env=env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    log_handle.close()
    LOCAL_PID_FILE.write_text(str(proc.pid))
    base = local_base_url(cfg)
    for _ in range(120):
        code, body = http_json(base + "/api/version", timeout=3)
        if code == 200:
            print(f"Local Ollama: {body}", flush=True)
            return proc.pid
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    tail = LOCAL_LOG_FILE.read_text(errors="ignore")[-3000:] if LOCAL_LOG_FILE.exists() else ""
    warn(tail)
    stop_local_server()
    raise RuntimeError("local ollama serve did not start")


def pull_model(cfg: dict, model: dict, context: int) -> None:
    env = local_ollama_env(cfg, model, context)
    ollama_bin = (cfg.get("local") or {}).get("ollama_bin", "ollama")
    print(f"Pulling {model['ollama_ref']} ...", flush=True)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    log_path = STATE_DIR / "local_pull.log"
    t0 = time.time()
    with open(log_path, "w") as log_handle:
        proc = subprocess.Popen(
            [ollama_bin, "pull", model["ollama_ref"]],
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
        )
        last_report = 0.0
        while proc.poll() is None:
            now = time.time()
            if now - last_report >= 15:
                print(f"pull running: {int(now - t0)}s", flush=True)
                last_report = now
            time.sleep(1)
    if proc.returncode != 0:
        tail = log_path.read_text(errors="ignore")[-2000:] if log_path.exists() else ""
        raise RuntimeError(f"ollama pull failed: {tail}")
    print(f"pull complete in {int(time.time() - t0)}s", flush=True)


def resolve_pulled_name(base: str, model: dict) -> str:
    code, body = http_json(base + "/api/tags", timeout=30)
    if code != 200 or not isinstance(body, dict):
        raise RuntimeError(f"could not list local models: {body}")
    names = [m.get("name", "") for m in body.get("models", [])]
    lower_ref = model["ollama_ref"].lower()
    for name in names:
        if name.lower() == lower_ref:
            return name
    repo = lower_ref.split(":", 1)[0]
    for name in names:
        if name.lower().startswith(repo):
            return name
    raise RuntimeError(f"pulled model missing from local /api/tags: {model['ollama_ref']}")


def create_alias(cfg: dict, model: dict, context: int, pulled: str, alias: str, extra_params: dict | None = None) -> None:
    env = local_ollama_env(cfg, model, context)
    ollama_bin = (cfg.get("local") or {}).get("ollama_bin", "ollama")
    lines = [f"FROM {pulled}"]
    if model.get("renderer"):
        lines.append(f"RENDERER {model['renderer']}")
    if model.get("parser"):
        lines.append(f"PARSER {model['parser']}")
    lines.append(f"PARAMETER num_ctx {context}")
    params = dict(model.get("sampler_params") or {})
    if extra_params:
        params.update(extra_params)
    for key, value in params.items():
        if isinstance(value, bool):
            value = "true" if value else "false"
        lines.append(f"PARAMETER {key} {value}")
    lines.append("")
    LOCAL_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    path = LOCAL_MODELS_DIR / ("Modelfile-" + alias.replace(":", "-"))
    path.write_text("\n".join(lines))
    result = subprocess.run(
        [ollama_bin, "create", alias, "-f", str(path)],
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ollama create {alias} failed: {(result.stdout + result.stderr)[-1500:]}")
    print(f"Created {alias}", flush=True)


def detect_local_vram_gb() -> float | None:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return None
        totals = [float(line.strip()) for line in result.stdout.splitlines() if line.strip()]
        if not totals:
            return None
        return sum(totals) / 1024.0
    except Exception:
        return None


def warn_if_spilled(base: str) -> None:
    code, body = http_json(base + "/api/ps", timeout=30)
    if code != 200 or not isinstance(body, dict):
        return
    for m in body.get("models", []):
        size = m.get("size") or 0
        vram = m.get("size_vram") or 0
        if size and vram and vram < size:
            pct = 100.0 * vram / size
            print(
                f"Warning: {m.get('name')} is {pct:.1f}% in VRAM ({vram / 1e9:.1f} GB of {size / 1e9:.1f} GB); CPU layers will be slow.",
                flush=True,
            )


def cmd_start(cfg: dict, args) -> int:
    model_key = args.model or cfg.get("default_model") or catalog.DEFAULT_MODEL
    try:
        model = catalog.get_model(model_key)
    except KeyError as exc:
        warn(str(exc))
        return 1
    if "local" not in (model.get("backends") or []):
        warn(f"model '{model['key']}' is not runnable on local hardware in this catalog")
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
    vram = detect_local_vram_gb()
    min_vram = model.get("min_vram_gb")
    if vram is not None and min_vram and vram + 0.5 < float(min_vram) and not getattr(args, "allow_partial", False):
        warn(
            f"model '{model['key']}' needs at least about {min_vram}GB VRAM; detected {vram:.1f}GB. "
            "Choose a smaller model or pass --allow-partial to run with CPU offload."
        )
        return 1
    if not resolve_time_limits(cfg, "local", args):
        return 1
    alias = model["ollama_alias"]
    alias_mtp = model.get("ollama_alias_mtp") if model.get("supports_mtp") else None
    active_alias = alias_mtp if (use_mtp and alias_mtp) else alias
    base = local_base_url(cfg)
    try:
        start_local_server(cfg, model, context)
        pull_model(cfg, model, context)
        pulled = resolve_pulled_name(base, model)
        create_alias(cfg, model, context, pulled, alias)
        if model.get("supports_mtp") and alias_mtp:
            extra = {}
            if model.get("mtp_draft_num_predict") is not None:
                extra["draft_num_predict"] = model["mtp_draft_num_predict"]
            create_alias(cfg, model, context, pulled, alias_mtp, extra)
        print(f"Loading {active_alias} ...", flush=True)
        t0 = time.time()
        timeout = float((cfg.get("local") or {}).get("load_timeout_seconds", 1200))
        code, body = http_json(
            base + "/api/chat",
            {
                "model": active_alias,
                "messages": [{"role": "user", "content": "Reply with exactly: READY"}],
                "stream": False,
                "think": False,
                "options": {"num_predict": 16},
            },
            timeout=timeout,
        )
        print(f"Warmup: HTTP {code} in {time.time() - t0:.1f}s {str(body)[:300]}", flush=True)
        if code != 200:
            raise RuntimeError(f"warmup failed: HTTP {code} {str(body)[:800]}")
        warn_if_spilled(base)
        code, ps = http_json(base + "/api/ps", timeout=30)
        if code == 200:
            print("Ollama /api/ps:", json.dumps(ps)[:1200], flush=True)
        ok = configure_provider(
            cfg,
            backend="local",
            model=model,
            base_url=base,
            model_id=active_alias,
            context=context,
        )
        if not ok:
            return 1
        save_state(
            backend="local",
            ready=True,
            model=model["key"],
            context=context,
            use_mtp=bool(use_mtp),
            alias=alias,
            active_alias=active_alias,
            base_url=base,
            provider_url=base + "/v1",
            local_pid=read_pid(),
            pid=read_pid(),
        )
        return 0
    except Exception as exc:
        warn(f"local start failed: {exc}")
        stop_local_server()
        return 1


def cmd_stop(cfg: dict, args) -> int:
    stop_local_server()
    if provider_base_url(cfg, "local"):
        remove_provider(cfg, "local")
    save_state(backend="local", set_active=False, ready=False, tunnel_url=None, provider_url=None, local_pid=None)
    if load_state("kaggle").get("slug"):
        save_state(backend="kaggle", set_active=True)
    print("Local Ollama stopped.", flush=True)
    return 0


def cmd_status(cfg: dict, args) -> int:
    state = load_state("local")
    backend = getattr(args, "backend", None) or state.get("backend") or cfg.get("default_backend", "kaggle")
    if backend != "local":
        warn("status for Kaggle backend is handled by Kaggle backend")
        return 1
    pid = read_pid()
    base_url = state.get("base_url") or local_base_url(cfg)
    code, body = http_json(base_url + "/api/version", timeout=5)
    print("Backend: local")
    print(f"Base URL: {base_url}")
    print(f"Process: {'pid ' + str(pid) if pid_alive(pid) else 'not running'}")
    print(f"Health: {code} {str(body)[:160]}")
    print(f"Model: {state.get('model') or cfg.get('default_model') or catalog.DEFAULT_MODEL}")
    print(f"Context: {state.get('context') or 'default'}")
    print(f"MTP: {bool(state.get('use_mtp', False))}")
    local_provider_url = provider_base_url(cfg, "local")
    provider_name = cfg["opencode"].get("local_provider", "local")
    print(f"OpenCode provider '{provider_name}': {'configured at ' + local_provider_url if local_provider_url else 'not configured'}")
    if code == 200:
        pcode, ps = http_json(base_url + "/api/ps", timeout=10)
        if pcode == 200:
            print("Loaded:", json.dumps(ps)[:1200])
    return 0


def cmd_sync(cfg: dict, args) -> int:
    state = load_state("local")
    model_key = getattr(args, "model", None) or state.get("model") or cfg.get("default_model") or catalog.DEFAULT_MODEL
    model = catalog.get_model(model_key)
    context = int(state.get("context") or catalog.default_context_for(model))
    base_url = state.get("base_url") or local_base_url(cfg)
    code, body = http_json(base_url + "/api/version", timeout=10)
    print(f"Local check: {code} {str(body)[:160]}", flush=True)
    if code != 200:
        warn("Local Ollama is not healthy; refusing to configure OpenCode.")
        return 1
    ok = configure_provider(
        cfg,
        backend="local",
        model=model,
        base_url=base_url,
        model_id=state.get("active_alias") or model["ollama_alias"],
        context=context,
    )
    if ok:
        save_state(backend="local", model=model["key"], context=context, base_url=base_url, provider_url=base_url + "/v1", ready=True)
    return 0 if ok else 1


def cmd_logs(cfg: dict, args) -> int:
    lines = getattr(args, "lines", 80)
    if LOCAL_LOG_FILE.exists():
        content = LOCAL_LOG_FILE.read_text(errors="replace").splitlines()
        print("\n".join(content[-lines:]))
        return 0
    print("No local log yet.")
    return 0
