"""OpenCode configuration editing and provider rendering."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .util import expand_path, run


def opencode_config_path(cfg: dict) -> Path:
    return expand_path(cfg["opencode"]["config_file"])


def configure_provider(
    cfg: dict,
    *,
    backend: str,
    model: dict,
    base_url: str,
    model_id: str,
    context: int,
    reload: bool = True,
) -> bool:
    path = opencode_config_path(cfg)
    text = path.read_text()
    provider_name = cfg["opencode"]["kaggle_provider"] if backend == "kaggle" else cfg["opencode"]["local_provider"]
    block = render_provider_block(cfg, provider_name=provider_name, backend=backend, model=model, base_url=base_url, model_id=model_id, context=context)
    new_text = replace_provider_in_text(text, provider_name, block)
    json.loads(new_text)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(new_text)
    os.chmod(tmp, path.stat().st_mode & 0o777)
    os.replace(tmp, path)
    print(f"Updated OpenCode provider '{provider_name}': {base_url}", flush=True)
    if reload and not reload_opencode():
        print("Warning: OpenCode did not reload; restart OpenCode if the catalog does not update.", flush=True)
    return True


def remove_provider(cfg: dict, backend: str) -> bool:
    path = opencode_config_path(cfg)
    if not path.exists():
        return True
    text = path.read_text()
    provider_name = cfg["opencode"]["kaggle_provider"] if backend == "kaggle" else cfg["opencode"]["local_provider"]
    new_text, removed = remove_provider_from_text(text, provider_name)
    if not removed:
        print(f"OpenCode provider '{provider_name}' already absent.", flush=True)
        return True
    json.loads(new_text)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(new_text)
    os.chmod(tmp, path.stat().st_mode & 0o777)
    os.replace(tmp, path)
    print(f"Removed OpenCode provider '{provider_name}'.", flush=True)
    if not reload_opencode():
        print("Warning: OpenCode did not reload; restart OpenCode if the catalog does not update.", flush=True)
    return True


def reload_opencode() -> bool:
    result = run(["opencode", "reload"], timeout=60)
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        print(f"opencode reload failed ({result.returncode}): {output[-800:]}", flush=True)
        return False
    if output:
        print(f"opencode reload: {output[-800:]}", flush=True)
    else:
        print("opencode reload: ok", flush=True)
    return True


def provider_base_url(cfg: dict, backend: str) -> str | None:
    try:
        data = json.loads(opencode_config_path(cfg).read_text())
        provider_name = cfg["opencode"]["kaggle_provider"] if backend == "kaggle" else cfg["opencode"]["local_provider"]
        return data.get("providers", {}).get(provider_name, {}).get("settings", {}).get("baseURL")
    except Exception:
        return None


def render_model_config(model: dict, model_id: str, context: int) -> dict:
    caps = model.get("capabilities") or {}
    input_modalities = ["text"]
    if caps.get("vision"):
        input_modalities.append("image")
    capabilities: dict = {
        "tools": bool(caps.get("tools", True)),
        "input": input_modalities,
        "output": ["text"],
    }
    reasoning = model.get("reasoning")
    if reasoning and reasoning.get("supported"):
        capabilities["reasoning"] = {k: v for k, v in reasoning.items() if k in ("supported", "toggle", "effort", "budget")}
    entry: dict = {
        "name": model["name"],
        "modelID": model_id,
        "limit": {
            "context": int(context),
            "output": int(model.get("output_tokens", 16384)),
        },
        "capabilities": capabilities,
    }
    if reasoning and reasoning.get("supported"):
        entry["compatibility"] = {"reasoningField": "reasoning"}
    variants = model.get("variants") or []
    if variants:
        entry["variants"] = variants
    return entry


def render_provider_block(
    cfg: dict,
    *,
    provider_name: str,
    backend: str,
    model: dict,
    base_url: str,
    model_id: str,
    context: int,
) -> str:
    if backend == "kaggle":
        display = "Kaggle"
        token_file = cfg["opencode"].get("kaggle_token_file", "~/.config/opencode/kaggle-token")
        api_key = "{file:" + str(token_file) + "}"
        settings = {
            "apiKey": api_key,
            "baseURL": base_url.rstrip("/") + "/v1",
            "timeout": False,
        }
    else:
        display = "Local PC"
        settings = {
            "apiKey": "ollama",
            "baseURL": base_url.rstrip("/") + "/v1",
            "timeout": False,
        }
    provider = {
        provider_name: {
            "name": display,
            "package": "@opencode/ai/providers/openai-compatible",
            "settings": settings,
            "models": {
                model["key"]: render_model_config(model, model_id, context),
            },
        }
    }
    inner = json.dumps(provider, indent=2)
    lines = inner.splitlines()[1:-1]
    return "\n".join("  " + line for line in lines)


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


def find_provider_span(text: str, name: str) -> tuple[int, int] | None:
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


def replace_provider_in_text(text: str, name: str, block: str) -> str:
    span = find_provider_span(text, name)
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


def remove_provider_from_text(text: str, name: str) -> tuple[str, bool]:
    span = find_provider_span(text, name)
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
        tail = end
        if tail < len(text) and text[tail] == "\n":
            tail += 1
        return text[:j] + text[tail:], True
    return text[:line_start] + text[end:], True
