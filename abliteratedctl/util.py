"""Shared configuration, state, and subprocess helpers."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_NAME = "abliteratedctl"
DEFAULT_MODEL = "qwen38-27b-abliterated"
KAGGLE_MAX_SESSION_SECONDS = 43200

CONFIG_DIR = Path(os.environ.get("ABLITERATED_CONFIG_DIR", Path.home() / ".config" / APP_NAME))
STATE_DIR = Path(os.environ.get("ABLITERATED_STATE_DIR", Path.home() / ".local" / "state" / APP_NAME))
DATA_DIR = Path(os.environ.get("ABLITERATED_DATA_DIR", Path.home() / ".local" / "share" / APP_NAME))
CONFIG_FILE = CONFIG_DIR / "config.json"
STATE_FILE = STATE_DIR / "state.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "default_backend": "kaggle",
    "default_model": DEFAULT_MODEL,
    "opencode": {
        "config_file": "~/.config/opencode/opencode.json",
        "kaggle_token_file": "~/.config/opencode/kaggle-token",
        "kaggle_provider": "kaggle",
        "local_provider": "local",
    },
    "kaggle": {
        "slug": None,
        "kernel_title": "Abliterated API",
        "accelerator": "NvidiaTeslaT4",
        "timeout_seconds": KAGGLE_MAX_SESSION_SECONDS,
        "idle_limit_seconds": 1800,
        "max_runtime_seconds": 42300,
        "workdir": None,
        "scheduler_timeout_seconds": 7200,
    },
    "local": {
        "host": "127.0.0.1",
        "port": 11435,
        "ollama_bin": "ollama",
        "models_dir": "~/.ollama/models",
        "keep_alive": "-1",
        "load_timeout_seconds": 1200,
    },
}


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_duration(value: str) -> int:
    text = str(value).strip().lower().replace(" ", "")
    if re.fullmatch(r"\d+", text):
        seconds = int(text)
        if seconds <= 0:
            raise ValueError("duration must be greater than 0")
        return seconds
    tokens = re.findall(r"(\d+(?:\.\d+)?)([hms])", text)
    if not tokens or "".join(f"{number}{unit}" for number, unit in tokens) != text:
        raise ValueError(f"invalid duration {value!r}")
    units = {"h": 3600, "m": 60, "s": 1}
    total = sum(float(number) * units[unit] for number, unit in tokens)
    seconds = int(round(total))
    if seconds <= 0:
        raise ValueError("duration must be greater than 0")
    return seconds


def format_duration(seconds: int) -> str:
    seconds = int(seconds)
    if seconds < 0:
        return str(seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs or not parts:
        parts.append(f"{secs}s")
    return "".join(parts)


def expand_path(value: str | os.PathLike) -> Path:
    return Path(os.path.expanduser(os.path.expandvars(str(value))))


def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG_FILE.exists():
        try:
            cfg = deep_merge(cfg, json.loads(CONFIG_FILE.read_text()))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"invalid config JSON at {CONFIG_FILE}: {exc}") from exc
    env_backend = os.environ.get("ABLITERATED_BACKEND")
    if env_backend:
        cfg["default_backend"] = env_backend
    env_model = os.environ.get("ABLITERATED_MODEL")
    if env_model:
        cfg["default_model"] = env_model
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2) + "\n")
    os.replace(tmp, CONFIG_FILE)


def state_path() -> Path:
    return STATE_FILE


def _read_raw_state() -> dict:
    path = STATE_FILE
    if path.exists():
        try:
            state = json.loads(path.read_text())
            if isinstance(state, dict):
                return state
        except json.JSONDecodeError:
            pass
    for candidate in (
        Path.cwd() / ".qwen38ctl" / "state.json",
        Path(__file__).resolve().parent.parent / ".qwen38ctl" / "state.json",
    ):
        if candidate.exists():
            try:
                state = json.loads(candidate.read_text())
                if isinstance(state, dict):
                    state.setdefault("backend", "kaggle")
                    state.setdefault("model", DEFAULT_MODEL)
                    return state
            except json.JSONDecodeError:
                pass
    return {}


def load_state(backend: str | None = None) -> dict:
    state = _read_raw_state()
    if not state:
        return {}
    nested = state.get("backends")
    if isinstance(nested, dict):
        active = backend or state.get("backend") or "kaggle"
        merged = dict(state)
        merged.update(nested.get(active) or {})
        merged["backend"] = active
        return merged
    if backend and state.get("backend") and state["backend"] != backend:
        return {"backend": backend}
    return state


def save_state(*, set_active: bool = True, **updates: Any) -> dict:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    raw: dict[str, Any] = {}
    if STATE_FILE.exists():
        try:
            raw = json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            raw = {}
    if not isinstance(raw.get("backends"), dict):
        old_backend = raw.get("backend") or "kaggle"
        old_entry = {k: v for k, v in raw.items() if k not in ("backend", "updated_at", "backends")}
        raw = {"backend": old_backend, "backends": {old_backend: old_entry} if old_entry else {}}
    backend = updates.get("backend")
    if backend:
        entry = dict(raw["backends"].get(backend) or {})
        entry.update(updates)
        raw["backends"][backend] = entry
        if set_active:
            raw["backend"] = backend
        for key in list(raw.keys()):
            if key not in ("backends", "backend", "updated_at"):
                raw.pop(key, None)
    else:
        raw.update(updates)
        active = raw.get("backend") or "kaggle"
        entry = dict(raw["backends"].get(active) or {})
        entry.update(updates)
        raw["backends"][active] = entry
    raw["updated_at"] = iso_now()
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(raw, indent=2) + "\n")
    os.replace(tmp, STATE_FILE)
    return load_state(backend or raw.get("backend"))


def run(cmd: list[str], *, timeout: float | None = None, check: bool = False, env: dict | None = None) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    if check and result.returncode != 0:
        detail = (result.stdout + result.stderr).strip()
        raise RuntimeError(f"{' '.join(cmd)} failed ({result.returncode}): {detail[-1200:]}")
    return result


def clean_subprocess_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    if extra:
        env.update(extra)
    return env


def find_kaggle_username() -> str | None:
    for path in (Path.home() / ".kaggle" / "kaggle.json", Path("/root/.kaggle/kaggle.json")):
        try:
            data = json.loads(path.read_text())
            username = data.get("username")
            if username:
                return str(username)
        except Exception:
            pass
    try:
        result = run(["kaggle", "config", "view"], timeout=20)
        text = (result.stdout or "") + "\n" + (result.stderr or "")
        match = re.search(r"^\s*-?\s*username\s*[:=]\s*(\S+)\s*$", text, re.M | re.I)
        if match:
            return match.group(1).strip("\"'")
    except Exception:
        pass
    return None


def repo_kernel_slug() -> str | None:
    for candidate in (Path.cwd() / "kaggle" / "kernel-metadata.json", Path(__file__).resolve().parent.parent / "kaggle" / "kernel-metadata.json"):
        try:
            data = json.loads(candidate.read_text())
            slug = data.get("id")
            if slug:
                return str(slug)
        except Exception:
            pass
    return None


def resolve_kaggle_slug(cfg: dict) -> str:
    slug = (cfg.get("kaggle") or {}).get("slug") or os.environ.get("ABLITERATED_KAGGLE_SLUG")
    if slug:
        return str(slug)
    slug = repo_kernel_slug()
    if slug:
        return slug
    username = find_kaggle_username()
    if not username:
        raise RuntimeError(
            "Could not determine Kaggle kernel slug. Set kaggle.slug in "
            f"{CONFIG_FILE} or set ABLITERATED_KAGGLE_SLUG=user/kernel."
        )
    return f"{username}/abliterated-api"


def parse_slug(slug: str) -> tuple[str, str]:
    if "/" not in slug:
        raise ValueError(f"expected kaggle slug user/kernel, got {slug!r}")
    author, kernel = slug.split("/", 1)
    return author, kernel


def provider_state_path() -> Path:
    return STATE_FILE


def command_exists(name: str) -> bool:
    from shutil import which
    return which(name) is not None


def info(message: str) -> None:
    print(message, flush=True)


def warn(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
