"""Command line interface for abliteratedctl."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import catalog, kaggle_backend, local_backend
from .bench import cmd_bench
from .opencode_config import provider_base_url
from .util import (
    CONFIG_FILE,
    STATE_DIR,
    STATE_FILE,
    command_exists,
    load_config,
    load_state,
    save_config,
    save_state,
    warn,
)


def cmd_models(cfg: dict, args) -> int:
    models = catalog.list_models()
    if getattr(args, "json", False):
        print(json.dumps(models, indent=2))
        return 0
    print(f"{'KEY':34} {'SIZE':>7} {'QUANT':8} {'CTX':>9} {'BACKENDS':14} BEST FOR")
    for m in models:
        backends = ",".join(m.get("backends") or [])
        best = "; ".join(m.get("best_for") or [])
        print(f"{m['key']:34} {m.get('size_gb', 0):6.1f}G {m.get('quant', ''):8} {m.get('default_context', 0):9} {backends:14} {best}")
    print("\nRun 'abliteratedctl start --model KEY' to serve one. Default backend is Kaggle.")
    return 0


def cmd_start(cfg: dict, args) -> int:
    backend = args.backend or cfg.get("default_backend", "kaggle")
    if not args.model and getattr(args, "model_positional", None):
        args.model = args.model_positional
    if backend == "kaggle":
        return kaggle_backend.cmd_start(cfg, args)
    if backend == "local":
        return local_backend.cmd_start(cfg, args)
    warn(f"unknown backend '{backend}' (use kaggle or local)")
    return 1


def active_backend(cfg: dict, args) -> str:
    state = load_state()
    return getattr(args, "backend", None) or state.get("backend") or cfg.get("default_backend", "kaggle")


def cmd_stop(cfg: dict, args) -> int:
    backend = active_backend(cfg, args)
    if backend == "kaggle":
        return kaggle_backend.cmd_stop(cfg, args)
    if backend == "local":
        return local_backend.cmd_stop(cfg, args)
    warn(f"unknown backend '{backend}'")
    return 1


def cmd_status(cfg: dict, args) -> int:
    backend = active_backend(cfg, args)
    if backend == "kaggle":
        return kaggle_backend.cmd_status(cfg, args)
    if backend == "local":
        return local_backend.cmd_status(cfg, args)
    warn(f"unknown backend '{backend}'")
    return 1


def cmd_sync(cfg: dict, args) -> int:
    backend = active_backend(cfg, args)
    if backend == "kaggle":
        return kaggle_backend.cmd_sync(cfg, args)
    if backend == "local":
        return local_backend.cmd_sync(cfg, args)
    warn(f"unknown backend '{backend}'")
    return 1


def cmd_logs(cfg: dict, args) -> int:
    backend = active_backend(cfg, args)
    if backend == "kaggle":
        return kaggle_backend.cmd_logs(cfg, args)
    if backend == "local":
        return local_backend.cmd_logs(cfg, args)
    warn(f"unknown backend '{backend}'")
    return 1


def cmd_wait(cfg: dict, args) -> int:
    state = load_state()
    backend = getattr(args, "backend", None) or state.get("backend") or "kaggle"
    if backend != "kaggle":
        warn("wait is only meaningful for the Kaggle backend; local start is synchronous")
        return 0
    return kaggle_backend.cmd_watch(cfg, args)


def cmd_engine_restart(cfg: dict, args) -> int:
    state = load_state()
    backend = active_backend(cfg, args)
    if backend != "kaggle":
        warn("engine-restart is only available for the Kaggle proxy admin endpoint")
        return 1
    base = state.get("tunnel_url") or provider_base_url(cfg, "kaggle")
    if not base:
        warn("no Kaggle tunnel URL in state")
        return 1
    if base.endswith("/v1"):
        base = base[:-3]
    token_file = cfg["opencode"].get("kaggle_token_file", "~/.config/opencode/kaggle-token")
    token = Path(token_file).expanduser().read_text().strip()
    env = {}
    for item in args.env or []:
        if "=" not in item:
            warn(f"expected KEY=VALUE, got {item!r}")
            return 1
        k, v = item.split("=", 1)
        env[k] = None if v == "null" else v
    payload = {"env": env}
    import urllib.request

    req = urllib.request.Request(
        base.rstrip("/") + "/admin/restart",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=60) as r:
            print(r.read().decode())
            return 0
    except Exception as exc:
        warn(f"admin restart failed: {exc}")
        return 1


def cmd_init(cfg: dict, args) -> int:
    if CONFIG_FILE.exists() and not getattr(args, "force", False):
        warn(f"config already exists at {CONFIG_FILE}; use --force to overwrite")
        return 1
    cfg = json.loads(json.dumps(cfg))
    if args.kaggle_slug:
        cfg["kaggle"]["slug"] = args.kaggle_slug
    if args.default_model:
        cfg["default_model"] = args.default_model
    if args.default_backend:
        cfg["default_backend"] = args.default_backend
    save_config(cfg)
    print(f"Wrote {CONFIG_FILE}")
    return 0


def cmd_doctor(cfg: dict, args) -> int:
    print("Commands:")
    for name in ("ollama", "kaggle", "browse", "opencode", "gh", "nvidia-smi"):
        print(f"  {name:12} {shutil.which(name) or 'missing'}")
    print(f"Config file: {CONFIG_FILE} ({'exists' if CONFIG_FILE.exists() else 'not created, using defaults'})")
    print(f"State file:  {STATE_FILE} ({'exists' if STATE_FILE.exists() else 'missing'})")
    state = load_state()
    if state:
        print("State:", json.dumps({k: state.get(k) for k in ("backend", "model", "ready", "status") if k in state}))
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,name,memory.total,memory.used", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            print("GPU:")
            print("  " + result.stdout.strip().replace("\n", "\n  "))
    except Exception:
        pass
    try:
        sg = kaggle_backend.resolve_kaggle_slug(cfg)
        print(f"Kaggle slug: {sg}")
    except Exception as exc:
        print(f"Kaggle slug: unresolved ({exc})")
    print(f"Default backend: {cfg.get('default_backend')}  default model: {cfg.get('default_model')}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="abliteratedctl",
        description="Serve abliterated models on Kaggle or a local PC and sync them to OpenCode.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_models = sub.add_parser("models", help="list models in the catalog")
    p_models.add_argument("--json", action="store_true")
    p_models.set_defaults(func=cmd_models)

    p_start = sub.add_parser("start", help="start the selected model (Kaggle by default)")
    p_start.add_argument("model_positional", nargs="?", help="model key")
    p_start.add_argument("--model", help="model key")
    p_start.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_start.add_argument("--context", type=int, default=None)
    mtp = p_start.add_mutually_exclusive_group()
    mtp.add_argument("--mtp", dest="mtp", action="store_true", default=None)
    mtp.add_argument("--no-mtp", dest="mtp", action="store_false", default=None)
    p_start.add_argument("--replace", action="store_true", help="cancel an active Kaggle session with a different config first")
    p_start.add_argument("--allow-partial", action="store_true", help="allow local models below the recommended VRAM with CPU offload")
    p_start.add_argument("--wait", action="store_true", help="wait for Kaggle READY in the foreground")
    p_start.add_argument("--wait-limit", type=int, default=None)
    p_start.add_argument("--kernel-timeout", metavar="DURATION", help="Kaggle kernel timeout, max 12h (default 12h)")
    p_start.add_argument("--max-runtime", metavar="DURATION", help="graceful notebook max runtime (default 11h45m)")
    p_start.add_argument("--idle-limit", metavar="DURATION", help="notebook idle shutdown (default 30m)")
    p_start.add_argument("--scheduler-timeout", metavar="DURATION", help="queue and setup wait limit (default 2h)")
    p_start.add_argument("--load-timeout", metavar="DURATION", help="local model load timeout (default 20m)")
    p_start.add_argument("--no-input", "--yes", dest="no_input", action="store_true", help="accept configured or default time limits without prompting")
    p_start.set_defaults(func=cmd_start)

    p_stop = sub.add_parser("stop", help="stop the active backend session")
    p_stop.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_stop.add_argument("--dry-run", action="store_true")
    p_stop.set_defaults(func=cmd_stop)

    p_status = sub.add_parser("status", help="show backend health and OpenCode provider state")
    p_status.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_status.set_defaults(func=cmd_status)

    p_sync = sub.add_parser("sync", help="sync the OpenCode provider for the active endpoint")
    p_sync.add_argument("url", nargs="?", help="Kaggle tunnel URL override")
    p_sync.add_argument("--model", default=None)
    p_sync.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_sync.set_defaults(func=cmd_sync)

    p_logs = sub.add_parser("logs", help="show recent logs")
    p_logs.add_argument("-n", "--lines", type=int, default=80)
    p_logs.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_logs.set_defaults(func=cmd_logs)

    p_wait = sub.add_parser("wait", help="watch the current Kaggle session until READY")
    p_wait.add_argument("--wait-limit", type=int, default=None)
    p_wait.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_wait.set_defaults(func=cmd_wait)

    p_track = sub.add_parser("track", help="follow the Kaggle watcher and exit on READY or failure")
    p_track.add_argument("--interval", type=int, default=10, metavar="SECONDS", help="state poll interval (default 10s)")
    p_track.add_argument("--timeout", metavar="DURATION", default=None, help="stop tracking after this duration")
    p_track.set_defaults(func=lambda cfg, args: kaggle_backend.cmd_track(cfg, args))

    p_bench = sub.add_parser("bench", help="audit prefill, decode, and streaming speed")
    p_bench.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_bench.add_argument("--model", default=None)
    p_bench.add_argument("--tokens", type=int, default=64)
    p_bench.add_argument("--fast", action="store_true", help="skip prefill tests")
    p_bench.add_argument("--json", action="store_true")
    p_bench.set_defaults(func=cmd_bench)

    p_engine = sub.add_parser("engine-restart", help="restart Ollama on Kaggle with whitelisted engine env overrides")
    p_engine.add_argument("--backend", choices=["kaggle", "local"], default=None)
    p_engine.add_argument("--env", action="append", help="KEY=VALUE, or KEY=null to unset")
    p_engine.set_defaults(func=cmd_engine_restart)

    p_init = sub.add_parser("init", help="write a config file")
    p_init.add_argument("--force", action="store_true")
    p_init.add_argument("--kaggle-slug", default=None)
    p_init.add_argument("--default-model", default=None)
    p_init.add_argument("--default-backend", choices=["kaggle", "local"], default=None)
    p_init.set_defaults(func=cmd_init)

    p_doctor = sub.add_parser("doctor", help="check local tools and configuration")
    p_doctor.set_defaults(func=cmd_doctor)

    p_watch = sub.add_parser("_watch", help=argparse.SUPPRESS)
    p_watch.add_argument("--wait-limit", type=int, default=None)
    p_watch.set_defaults(func=lambda cfg, args: kaggle_backend.cmd_watch(cfg, args))

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = load_config()
    except Exception as exc:
        warn(str(exc))
        return 1
    try:
        return int(args.func(cfg, args) or 0)
    except KeyboardInterrupt:
        warn("Interrupted.")
        return 130
    except Exception as exc:
        warn(f"Error: {exc}")
        return 1
