"""Interactive time-limit prompts and duration parsing."""
from __future__ import annotations

import sys
from typing import Any

from .util import (
    DEFAULT_CONFIG,
    KAGGLE_MAX_SESSION_SECONDS,
    format_duration,
    parse_duration,
    save_config,
    warn,
)

LIMIT_SPECS: dict[str, tuple[tuple[str, str, str, str], ...]] = {
    "kaggle": (
        (
            "timeout_seconds",
            "kernel_timeout",
            "Kaggle kernel timeout",
            f"passed to kaggle kernels push --timeout; max {format_duration(KAGGLE_MAX_SESSION_SECONDS)}",
        ),
        (
            "max_runtime_seconds",
            "max_runtime",
            "Notebook max runtime",
            "graceful notebook exit; must not exceed the kernel timeout",
        ),
        (
            "idle_limit_seconds",
            "idle_limit",
            "Idle shutdown",
            "exit after this much time without inference requests",
        ),
        (
            "scheduler_timeout_seconds",
            "scheduler_timeout",
            "Queue/setup wait limit",
            "how long wait or the watcher waits for READY",
        ),
    ),
    "local": (
        (
            "load_timeout_seconds",
            "load_timeout",
            "Model load timeout",
            "warmup request timeout while loading the model",
        ),
    ),
}


def validate_limit(key: str, value: int, limits: dict[str, int]) -> str | None:
    if value <= 0:
        return f"{key} must be greater than 0 seconds"
    if key == "timeout_seconds" and value > KAGGLE_MAX_SESSION_SECONDS:
        return (
            f"Kaggle caps CPU/GPU sessions at {format_duration(KAGGLE_MAX_SESSION_SECONDS)} "
            f"({KAGGLE_MAX_SESSION_SECONDS}s); choose a value at or below that."
        )
    if key == "max_runtime_seconds":
        timeout = limits.get("timeout_seconds")
        if timeout is not None and value > timeout:
            return (
                "Notebook max runtime cannot exceed the kernel timeout "
                f"({format_duration(timeout)} / {timeout}s)."
            )
    return None


def _prompt_value(label: str, note: str, value: int) -> int:
    while True:
        prompt = f"  {label} [{format_duration(value)} ({value}s)]: "
        try:
            raw = input(prompt).strip()
        except EOFError:
            print(flush=True)
            return value
        if not raw:
            return value
        try:
            return parse_duration(raw)
        except ValueError as exc:
            warn(f"{exc}. Use seconds or a duration such as 12h, 30m, or 1h30m.")


def resolve_time_limits(cfg: dict, backend: str, args: Any) -> bool:
    specs = LIMIT_SPECS.get(backend)
    if not specs:
        return True
    section = cfg.setdefault(backend, {})
    defaults = DEFAULT_CONFIG[backend]
    limits: dict[str, int] = {}

    for key, attr, _label, _note in specs:
        override = getattr(args, attr, None)
        if override is not None:
            try:
                limits[key] = parse_duration(str(override))
            except ValueError as exc:
                warn(f"invalid --{attr.replace('_', '-')}: {exc}")
                return False
            error = validate_limit(key, limits[key], limits)
            if error:
                warn(error)
                return False
        else:
            limits[key] = int(section.get(key, defaults[key]))

    interactive = not getattr(args, "no_input", False) and sys.stdin.isatty()
    if interactive:
        print("Time limits (press Enter to accept the suggested value; formats: 12h, 30m, 1800s):", flush=True)
        for key, _attr, label, note in specs:
            if key == "max_runtime_seconds":
                timeout = limits.get("timeout_seconds")
                if timeout is not None and limits[key] > timeout:
                    limits[key] = timeout if timeout <= 900 else timeout - 900
            while True:
                value = _prompt_value(label, note, limits[key])
                error = validate_limit(key, value, limits)
                if error:
                    warn(error)
                    continue
                limits[key] = value
                break

    for key, attr, label, _note in specs:
        if (
            key == "max_runtime_seconds"
            and limits.get("timeout_seconds") is not None
            and limits[key] > limits["timeout_seconds"]
        ):
            warn(
                f"notebook max runtime ({format_duration(limits[key])}) exceeds the kernel timeout; "
                f"clamping to {format_duration(limits['timeout_seconds'])}."
            )
            limits[key] = limits["timeout_seconds"]

    changed = False
    summary = []
    for key, _attr, label, _note in specs:
        value = limits[key]
        if section.get(key) != value:
            section[key] = value
            changed = True
        summary.append(f"{label.lower()} {format_duration(value)}")
    if changed:
        save_config(cfg)
        print(f"Saved time limits: {'; '.join(summary)}", flush=True)
    return True
