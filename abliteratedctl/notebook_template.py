"""Generate the Kaggle notebook for a selected model and engine."""
from __future__ import annotations

import base64
import json
from pathlib import Path

SETUP_CELL = r'''import os, shutil, subprocess, sys
from pathlib import Path

SCRATCH = Path("/kaggle/temp")
SCRATCH.mkdir(parents=True, exist_ok=True)

def sh(cmd, check=True):
    print(f"$ {cmd}", flush=True)
    r = subprocess.run(cmd, shell=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"command failed ({r.returncode}): {cmd}")
    return r

print(subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout, flush=True)
print(subprocess.run(["nvidia-smi", "--query-gpu=index,name,memory.total,driver_version", "--format=csv,noheader"], capture_output=True, text=True).stdout, flush=True)
print(subprocess.run(["df", "-h", "/kaggle/working", str(SCRATCH), "/"], capture_output=True, text=True).stdout, flush=True)

sh("apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq zstd curl ca-certificates")

if not shutil.which("ollama"):
    sh(f"curl -fL --retry 3 --retry-delay 3 https://ollama.com/download/ollama-linux-amd64.tar.zst -o {SCRATCH}/ollama.tar.zst")
    sh(f"tar --zstd -xf {SCRATCH}/ollama.tar.zst -C /usr/local")
    os.remove(f"{SCRATCH}/ollama.tar.zst")
print(subprocess.run(["ollama", "--version"], capture_output=True, text=True).stdout, flush=True)

sh("curl -fsSL https://opentunnel.xyz/install -o /kaggle/temp/opentunnel-install.sh")
sh("OPENTUNNEL_INSTALL=/usr/local/bin sh /kaggle/temp/opentunnel-install.sh")
print(subprocess.run(["/usr/local/bin/opentunnel", "--version"], capture_output=True, text=True).stdout, flush=True)

uv_bin = shutil.which("uv")
if not uv_bin:
    for candidate in ("/root/.local/bin/uv", str(Path.home() / ".local/bin/uv")):
        if Path(candidate).exists():
            uv_bin = candidate
            break
if not uv_bin:
    sh("curl -LsSf https://astral.sh/uv/install.sh | sh", check=False)
    for candidate in ("/root/.local/bin/uv", str(Path.home() / ".local/bin/uv")):
        if Path(candidate).exists():
            uv_bin = candidate
            break
if uv_bin:
    print("using uv:", uv_bin, flush=True)
    sh(f"{uv_bin} pip install --system -q -U fastapi uvicorn httpx")
else:
    print("uv unavailable; falling back to pip", flush=True)
    sh(f"{sys.executable} -m pip install -q -U fastapi uvicorn httpx")
import fastapi, uvicorn, httpx
from importlib.metadata import version as pkg_version
print("package versions:", "fastapi", pkg_version("fastapi"), "uvicorn", pkg_version("uvicorn"), "httpx", pkg_version("httpx"), flush=True)
print("setup done", flush=True)
'''

SERVE_TEMPLATE = r'''import asyncio, base64, json, os, re, shutil, signal, subprocess, sys, threading, time
from pathlib import Path
import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

PROXY_TOKEN = __PROXY_TOKEN__
CFG = json.loads(base64.b64decode("__CONFIG_B64__").decode("utf-8"))
CTX = int(CFG["context"])
MODEL_ALIAS = CFG["alias"]
MODEL_ALIAS_MTP = CFG.get("alias_mtp")
ACTIVE_ALIAS = CFG.get("active_alias") or MODEL_ALIAS
MODEL_REF = CFG["ollama_ref"]
OLLAMA_URL = "http://127.0.0.1:11434"
PROXY_PORT = int(CFG.get("proxy_port", 8080))
IDLE_LIMIT = int(CFG.get("idle_limit", 1800))
MAX_RUNTIME = int(CFG.get("max_runtime", 21600))
COMMON_ENV = dict(CFG.get("common_env") or {})
ENGINE_ENV = dict((CFG.get("engine") or {}).get("env") or {})
FALLBACK_ENV = (CFG.get("engine") or {}).get("fallback_env")
USE_MTP = bool(CFG.get("use_mtp"))
RENDERER = CFG.get("renderer")
PARSER = CFG.get("parser")
PARAMS = dict(CFG.get("params") or {})
MTP_DRAFT = CFG.get("mtp_draft_num_predict")
MODEL_NAME = CFG.get("model_name") or MODEL_ALIAS

print(f"Config: ctx={CTX}, model={MODEL_NAME}, ref={MODEL_REF}, active={ACTIVE_ALIAS}, renderer={RENDERER}, parser={PARSER}, mtp={USE_MTP}, engine={ENGINE_ENV}", flush=True)

# ---------------------------------------------------------------- Ollama server
ollama_log_path = Path("/kaggle/temp/ollama-serve.log")
ollama_state = {"proc": None, "log_handle": None, "overrides": {}}

def read_log(path, limit=3000):
    try:
        return path.read_text(errors="ignore")[-limit:]
    except Exception:
        return ""

def build_ollama_env(overrides=None):
    e = os.environ.copy()
    e.update(COMMON_ENV)
    for k, v in ENGINE_ENV.items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = str(v)
    if overrides:
        for k, v in overrides.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = str(v)
    return e

def stop_ollama():
    proc = ollama_state.get("proc")
    if proc is not None and proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
        try:
            proc.wait(timeout=20)
        except Exception:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
    log_handle = ollama_state.get("log_handle")
    if log_handle is not None:
        try:
            log_handle.close()
        except Exception:
            pass
    ollama_state["proc"] = None
    ollama_state["log_handle"] = None
    time.sleep(0.5)

def start_ollama(overrides=None):
    stop_ollama()
    full_env = build_ollama_env(overrides)
    Path(full_env["OLLAMA_MODELS"]).mkdir(parents=True, exist_ok=True)
    log_handle = open(ollama_log_path, "a")
    log_handle.write(f"\n=== start ollama {time.strftime('%Y-%m-%d %H:%M:%S')} overrides={overrides or {}} ===\n")
    log_handle.flush()
    proc = subprocess.Popen(
        ["ollama", "serve"],
        env=full_env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    ollama_state["proc"] = proc
    ollama_state["log_handle"] = log_handle
    ollama_state["overrides"] = dict(overrides or {})
    for _ in range(120):
        try:
            r = httpx.get(OLLAMA_URL + "/api/version", timeout=2)
            if r.status_code == 200:
                print("Ollama:", r.json(), flush=True)
                return proc
        except Exception:
            pass
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    print(read_log(ollama_log_path), flush=True)
    raise RuntimeError("ollama serve did not start")

env = build_ollama_env()
ollama_proc = start_ollama()

# ---------------------------------------------------------------- auth proxy and admin
last_activity = {"t": time.time()}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
client = httpx.AsyncClient(
    timeout=httpx.Timeout(connect=10.0, read=None, write=60.0, pool=None),
    follow_redirects=False,
)

def forward_headers(request: Request):
    h = {}
    for k, v in request.headers.items():
        kl = k.lower()
        if kl in ("host", "content-length", "authorization", "accept-encoding", "connection"):
            continue
        h[k] = v
    h["accept-encoding"] = "identity"
    return h

def is_inference(path: str):
    return path.startswith(("v1/chat/completions", "api/chat", "api/generate", "v1/completions"))

def authorized(request: Request):
    return request.headers.get("authorization", "") == f"Bearer {PROXY_TOKEN}"

ALLOWED_ADMIN_ENV = {
    "OLLAMA_KV_CACHE_TYPE",
    "OLLAMA_FLASH_ATTENTION",
    "OLLAMA_CONTEXT_LENGTH",
    "OLLAMA_NUM_PARALLEL",
    "LLAMA_ARG_SPLIT_MODE",
    "LLAMA_ARG_TENSOR_SPLIT",
    "LLAMA_ARG_FIT",
    "LLAMA_ARG_FIT_TARGET",
    "LLAMA_ARG_FIT_CTX",
    "LLAMA_ARG_N_GPU_LAYERS",
    "LLAMA_SHARE_COMPUTE_BUFFERS",
}

@app.post("/admin/restart")
async def admin_restart(request: Request):
    if not authorized(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"error": "invalid JSON body"}, status_code=400)
    overrides = payload.get("env") or {}
    if not isinstance(overrides, dict):
        return JSONResponse({"error": "env must be an object"}, status_code=400)
    clean = {}
    for k, v in overrides.items():
        if k not in ALLOWED_ADMIN_ENV:
            return JSONResponse({"error": f"env key not allowed: {k}"}, status_code=400)
        clean[k] = None if v is None else str(v)
    loop = asyncio.get_running_loop()
    try:
        await loop.run_in_executor(None, start_ollama, clean)
    except Exception as e:
        return JSONResponse({"error": f"restart failed: {e}", "log_tail": read_log(ollama_log_path, 4000)}, status_code=500)
    last_activity["t"] = time.time()
    try:
        ps = httpx.get(OLLAMA_URL + "/api/ps", timeout=10).json()
    except Exception as e:
        ps = {"error": str(e)}
    return {"restarted": True, "overrides": clean, "ps": ps}

@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "HEAD", "PATCH"])
async def proxy(path: str, request: Request):
    if not authorized(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.body()
    if request.method == "POST" and is_inference(path):
        last_activity["t"] = time.time()
    url = f"{OLLAMA_URL}/{path}"
    if request.url.query:
        url += "?" + request.url.query
    headers = forward_headers(request)

    if path == "v1/chat/completions" and request.method == "POST":
        try:
            payload = json.loads(body) if body else {}
        except Exception:
            payload = {}
        if payload.get("stream") is True:
            upstream_task = asyncio.create_task(
                client.send(client.build_request(request.method, url, headers=headers, content=body), stream=True)
            )

            async def sse_stream():
                done, _ = await asyncio.wait({upstream_task}, timeout=2.0)
                if not done:
                    yield b": keepalive\n\n"
                while not upstream_task.done():
                    done, _ = await asyncio.wait({upstream_task}, timeout=10.0)
                    if not done:
                        yield b": keepalive\n\n"
                try:
                    resp = upstream_task.result()
                except Exception as e:
                    err = json.dumps({"error": {"message": str(e), "type": "server_error"}})
                    yield f"data: {err}\n\ndata: [DONE]\n\n".encode()
                    return
                if resp.status_code != 200 or "text/event-stream" not in resp.headers.get("content-type", ""):
                    raw = await resp.aread()
                    await resp.aclose()
                    msg = f"upstream {resp.status_code}: {raw.decode('utf-8', 'replace')[:2000]}"
                    err = json.dumps({"error": {"message": msg, "type": "server_error"}})
                    yield f"data: {err}\n\ndata: [DONE]\n\n".encode()
                    return
                try:
                    async for chunk in resp.aiter_raw():
                        if chunk:
                            yield chunk
                finally:
                    await resp.aclose()

            return StreamingResponse(
                sse_stream(),
                status_code=200,
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )

    try:
        resp = await client.send(client.build_request(request.method, url, headers=headers, content=body), stream=True)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=502)
    ctype = resp.headers.get("content-type", "")
    out_headers = {
        k: v for k, v in resp.headers.items()
        if k.lower() not in ("content-length", "transfer-encoding", "connection", "content-encoding")
    }
    if "text/event-stream" in ctype or "ndjson" in ctype:
        async def gen():
            try:
                async for chunk in resp.aiter_raw():
                    yield chunk
            finally:
                await resp.aclose()
        return StreamingResponse(gen(), status_code=resp.status_code, headers=out_headers, media_type=ctype or None)
    content = await resp.aread()
    await resp.aclose()
    return Response(content=content, status_code=resp.status_code, headers=out_headers, media_type=ctype or None)

uv_config = uvicorn.Config(app, host="127.0.0.1", port=PROXY_PORT, log_level="warning", access_log=False)
uv_server = uvicorn.Server(uv_config)
threading.Thread(target=uv_server.run, daemon=True).start()
proxy_up = False
for _ in range(30):
    try:
        r = httpx.get(f"http://127.0.0.1:{PROXY_PORT}/api/version", timeout=2)
        if r.status_code in (200, 401):
            proxy_up = True
            break
    except Exception:
        pass
    time.sleep(0.5)
if not proxy_up:
    raise RuntimeError("local auth proxy did not start")

# ---------------------------------------------------------------- tunnel
OT = "/usr/local/bin/opentunnel"
ot_env = os.environ.copy()
ot_env["PATH"] = "/usr/local/bin"
ot_log_dir = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "opentunnel" / "default"

def ot_status():
    r = subprocess.run([OT, "status"], env=ot_env, capture_output=True, text=True, timeout=30)
    return (r.stdout or "") + (r.stderr or "")

print("Creating OpenTunnel route...", flush=True)
ot_add = subprocess.run(
    [OT, "route", "add", f"127.0.0.1:{PROXY_PORT}"],
    env=ot_env, capture_output=True, text=True, timeout=600,
)
ot_add_text = (ot_add.stdout or "") + (ot_add.stderr or "")
print(ot_add_text[-3000:], flush=True)
tunnel_url = None
m = re.search(r"https://[a-z0-9-]+\.[a-z0-9]+\.opentunnel\.xyz", ot_add_text)
if m:
    tunnel_url = m.group(0)

status_text = ot_status()
if ot_add.returncode != 0 or not tunnel_url:
    print(status_text[-2000:], flush=True)
    if not tunnel_url:
        m = re.search(r"https://[a-z0-9-]+\.[a-z0-9]+\.opentunnel\.xyz", status_text)
        if m:
            tunnel_url = m.group(0)

if tunnel_url and "Service: connected" not in status_text and "Service: running" not in status_text:
    print("Starting OpenTunnel service...", flush=True)
    ot_fg_log_path = Path("/kaggle/temp/opentunnel-serve.log")
    ot_fg_log = open(ot_fg_log_path, "w")
    subprocess.Popen(
        [OT, "--profile", "default", "serve"],
        env=ot_env, stdin=subprocess.DEVNULL, stdout=ot_fg_log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )

if not tunnel_url:
    raise RuntimeError("OpenTunnel did not produce a URL")
print("TUNNEL_URL=" + tunnel_url, flush=True)

tunnel_ok = False
for i in range(180):
    try:
        r = httpx.get(tunnel_url + "/api/version", headers={"Authorization": f"Bearer {PROXY_TOKEN}"}, timeout=10)
        if r.status_code == 200:
            print("Tunnel reachable:", r.text[:120], flush=True)
            tunnel_ok = True
            break
        if i % 10 == 0:
            print(f"tunnel check {i + 1}: HTTP {r.status_code} {r.text[:160]}", flush=True)
    except Exception as e:
        if i % 10 == 0:
            print(f"tunnel check {i + 1}: {type(e).__name__}: {e}", flush=True)
    time.sleep(2)
if not tunnel_ok:
    print(ot_status()[-2000:], flush=True)
    for p in (ot_log_dir / "daemon.log", Path("/kaggle/temp/opentunnel-serve.log")):
        print(f"--- {p} ---", flush=True)
        print(read_log(p, 4000), flush=True)
    raise RuntimeError("tunnel not reachable")

# ---------------------------------------------------------------- pull model
print("Pulling model:", MODEL_REF, flush=True)
pull_log_path = Path("/kaggle/temp/ollama-pull.log")
pull_log = open(pull_log_path, "w")
pull_proc = subprocess.Popen(["ollama", "pull", MODEL_REF], env=env, stdout=pull_log, stderr=subprocess.STDOUT)
t0 = time.time()
last_report = 0.0
while pull_proc.poll() is None:
    now = time.time()
    if now - last_report >= 20:
        try:
            total = sum(p.stat().st_size for p in Path(COMMON_ENV["OLLAMA_MODELS"]).rglob("*") if p.is_file())
            print(f"pull: {total / 1e9:.2f} GB on disk ({int(now - t0)}s)", flush=True)
        except Exception:
            pass
        last_report = now
    time.sleep(2)
if pull_proc.returncode != 0:
    print(read_log(pull_log_path, 4000), flush=True)
    raise RuntimeError("ollama pull failed")
print(f"pull complete in {int(time.time() - t0)}s", flush=True)

tags = httpx.get(OLLAMA_URL + "/api/tags", timeout=30).json()
names = [m["name"] for m in tags.get("models", [])]
print("Ollama models:", names, flush=True)
pulled = None
for n in names:
    if n.lower() == MODEL_REF.lower():
        pulled = n
        break
if not pulled:
    repo_part = MODEL_REF.split(":", 1)[0].lower()
    for n in names:
        if n.lower().startswith(repo_part):
            pulled = n
            break
if not pulled:
    for n in names:
        if n.lower().startswith("hf.co/"):
            pulled = n
            break
if not pulled:
    raise RuntimeError("pulled model missing from /api/tags")

def param_line(key, value):
    if isinstance(value, bool):
        value = "true" if value else "false"
    return f"PARAMETER {key} {value}"

def create_alias(alias, extra_params=None):
    lines = [f"FROM {pulled}"]
    if RENDERER:
        lines.append(f"RENDERER {RENDERER}")
    if PARSER:
        lines.append(f"PARSER {PARSER}")
    lines.append(param_line("num_ctx", CTX))
    merged = dict(PARAMS)
    if extra_params:
        merged.update(extra_params)
    for key, value in merged.items():
        lines.append(param_line(key, value))
    lines.append("")
    modelfile = "\n".join(lines)
    path = Path("/tmp/Modelfile-" + alias.replace(":", "-"))
    path.write_text(modelfile)
    cr = subprocess.run(
        ["ollama", "create", alias, "-f", str(path)],
        env=env, capture_output=True, text=True,
    )
    if cr.returncode == 0:
        print("Created", alias, "from", pulled, "renderer=", RENDERER, "parser=", PARSER, flush=True)
    else:
        print("ollama create failed for", alias, ":", (cr.stdout + cr.stderr)[-1500:], flush=True)
        if alias == MODEL_ALIAS:
            print("Falling back to ollama cp", flush=True)
            subprocess.run(["ollama", "cp", pulled, alias], env=env, check=True)

create_alias(MODEL_ALIAS)
if CFG.get("supports_mtp") and MODEL_ALIAS_MTP:
    extra = {}
    if MTP_DRAFT is not None:
        extra["draft_num_predict"] = MTP_DRAFT
    create_alias(MODEL_ALIAS_MTP, extra)
    if USE_MTP:
        print("Using MTP alias:", ACTIVE_ALIAS, flush=True)

show_modelfile = subprocess.run(
    ["ollama", "show", "--modelfile", ACTIVE_ALIAS], capture_output=True, text=True
).stdout
for line in show_modelfile.splitlines():
    if line.startswith(("FROM", "RENDERER", "PARSER", "PARAMETER")):
        print("modelfile:", line[:240], flush=True)

info = httpx.post(OLLAMA_URL + "/api/show", json={"model": ACTIVE_ALIAS}, timeout=60).json()
print("Capabilities:", info.get("capabilities"), flush=True)
print("Thinking metadata:", info.get("thinking"), flush=True)
print("Model keys:", sorted(k for k in info.keys() if k not in ("template", "model_info", "modified_at")), flush=True)

# ---------------------------------------------------------------- warmup / load
def run_warmup():
    return httpx.post(
        OLLAMA_URL + "/api/chat",
        json={
            "model": ACTIVE_ALIAS,
            "messages": [{"role": "user", "content": "Reply with exactly: READY"}],
            "stream": False,
            "think": False,
            "options": {"num_predict": 16},
        },
        timeout=900,
    )

print("Loading model on GPU...", flush=True)
t0 = time.time()
try:
    r = run_warmup()
    print("Warmup:", r.status_code, f"{time.time() - t0:.1f}s", r.text[:400], flush=True)
    if r.status_code != 200:
        raise RuntimeError(f"warmup HTTP {r.status_code}: {r.text[:300]}")
except Exception as e:
    print("Warmup failed:", type(e).__name__, str(e)[:500], flush=True)
    print("--- ollama serve log tail ---", flush=True)
    for line in read_log(ollama_log_path, 6000).splitlines()[-40:]:
        print(line[:400], flush=True)
    if FALLBACK_ENV is None:
        raise
    print("Falling back to configured layer/lower-memory engine...", flush=True)
    start_ollama(FALLBACK_ENV)
    time.sleep(2)
    t0 = time.time()
    r = run_warmup()
    print("Fallback warmup:", r.status_code, f"{time.time() - t0:.1f}s", r.text[:400], flush=True)
    if r.status_code != 200:
        raise RuntimeError("fallback warmup failed")
print("Active Ollama overrides:", ollama_state.get("overrides"), flush=True)

print(subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout, flush=True)
try:
    ps = httpx.get(OLLAMA_URL + "/api/ps", timeout=30).json()
    print("Ollama /api/ps:", json.dumps(ps)[:1600], flush=True)
except Exception as e:
    print("ps error:", e, flush=True)
print(subprocess.run(
    ["nvidia-smi", "--query-gpu=index,memory.used,memory.total,utilization.gpu", "--format=csv,noheader"],
    capture_output=True, text=True,
).stdout, flush=True)

print("Testing native tool call...", flush=True)
try:
    tr = httpx.post(
        OLLAMA_URL + "/api/chat",
        json={
            "model": ACTIVE_ALIAS,
            "messages": [{"role": "user", "content": "Use the get_weather tool to check the weather in Paris. Call the tool."}],
            "tools": [{
                "type": "function",
                "function": {
                    "name": "get_weather",
                    "description": "Get current weather for a city",
                    "parameters": {
                        "type": "object",
                        "properties": {"city": {"type": "string"}},
                        "required": ["city"],
                    },
                },
            }],
            "stream": False,
            "think": False,
            "options": {"num_predict": 128},
        },
        timeout=300,
    )
    tj = tr.json()
    print("Tool test status:", tr.status_code, "tool_calls:", json.dumps(tj.get("message", {}).get("tool_calls"))[:500], flush=True)
except Exception as e:
    print("Tool test error:", e, flush=True)
print("--- ollama serve log tail ---", flush=True)
for line in read_log(ollama_log_path, 6000).splitlines()[-25:]:
    print(line[:400], flush=True)

# ---------------------------------------------------------------- keepalive
started = time.time()
last_activity["t"] = time.time()
print("READY " + tunnel_url, flush=True)
while True:
    time.sleep(15)
    now = time.time()
    idle = now - last_activity["t"]
    if idle > IDLE_LIMIT:
        print(f"Idle for {int(idle)}s, shutting down.", flush=True)
        break
    if now - started > MAX_RUNTIME:
        print("Max runtime reached, shutting down.", flush=True)
        break
'''


def notebook_config_for_kaggle(model: dict, *, context: int, alias: str, alias_mtp: str | None, use_mtp: bool, idle_limit: int = 1800, max_runtime: int = 21600, proxy_port: int = 8080) -> dict:
    engine = dict((model.get("engine") or {}).get("kaggle") or {})
    if not engine:
        raise ValueError(f"model {model['key']} has no Kaggle engine configuration")
    params = dict(model.get("sampler_params") or {})
    return {
        "model": model["key"],
        "model_name": model["name"],
        "context": int(context),
        "alias": alias,
        "alias_mtp": alias_mtp,
        "active_alias": alias_mtp if (use_mtp and alias_mtp) else alias,
        "ollama_ref": model["ollama_ref"],
        "renderer": model.get("renderer"),
        "parser": model.get("parser"),
        "params": params,
        "supports_mtp": bool(model.get("supports_mtp")),
        "mtp_draft_num_predict": model.get("mtp_draft_num_predict"),
        "use_mtp": bool(use_mtp and alias_mtp),
        "engine": engine,
        "common_env": {
            "OLLAMA_HOST": "127.0.0.1:11434",
            "OLLAMA_MODELS": "/kaggle/temp/ollama-models",
            "OLLAMA_CONTEXT_LENGTH": str(context),
            "OLLAMA_KV_CACHE_TYPE": "q8_0",
            "OLLAMA_FLASH_ATTENTION": "1",
            "OLLAMA_NUM_PARALLEL": "1",
            "OLLAMA_MAX_LOADED_MODELS": "1",
            "OLLAMA_KEEP_ALIVE": "-1",
            "OLLAMA_SCHED_SPREAD": "1",
        },
        "idle_limit": int(idle_limit),
        "max_runtime": int(max_runtime),
        "proxy_port": int(proxy_port),
    }


def markdown_cell(model: dict, context: int, use_mtp: bool) -> str:
    mtp = " plus MTP alias" if model.get("supports_mtp") else ""
    return f"""# {model['name']} API (Kaggle)

Serves `{model['ollama_ref']}` through Ollama behind a bearer-token proxy and an OpenTunnel URL for OpenCode.

- Model key: `{model['key']}`
- Context: {context:,} tokens, q8_0 KV cache, flash attention.
- Renderer and parser: `{model.get('renderer')}` / `{model.get('parser')}`.
- MTP: {'enabled' if use_mtp else 'available as optional alias' if model.get('supports_mtp') else 'not used'}{mtp}.
- License: {model.get('license', 'see upstream model card')}.
- Auto-stops after the configured idle limit or maximum runtime.
"""


def build_notebook(model: dict, *, token: str, context: int, alias: str, alias_mtp: str | None, use_mtp: bool, idle_limit: int = 1800, max_runtime: int = 21600, proxy_port: int = 8080) -> dict:
    cfg = notebook_config_for_kaggle(
        model,
        context=context,
        alias=alias,
        alias_mtp=alias_mtp,
        use_mtp=use_mtp,
        idle_limit=idle_limit,
        max_runtime=max_runtime,
        proxy_port=proxy_port,
    )
    encoded = base64.b64encode(json.dumps(cfg).encode()).decode()
    serve_src = SERVE_TEMPLATE.replace("__PROXY_TOKEN__", json.dumps(token)).replace("__CONFIG_B64__", encoded)
    compile(serve_src, "serve_cell", "exec")
    compile(SETUP_CELL, "setup_cell", "exec")
    md = markdown_cell(model, context, use_mtp)

    def lines(s: str) -> list[str]:
        return s.splitlines(keepends=True)

    return {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": lines(md)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(SETUP_CELL)},
            {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines(serve_src)},
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
