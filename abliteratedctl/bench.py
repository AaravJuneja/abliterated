"""Throughput audit for the active Kaggle or local endpoint."""
from __future__ import annotations

import json
import statistics
import time
import urllib.error
import urllib.request

from . import catalog
from .local_backend import local_base_url
from .opencode_config import provider_base_url
from .util import expand_path, load_state, warn


def _endpoint(cfg: dict, args) -> tuple[str, dict[str, str], str]:
    initial = load_state()
    backend = getattr(args, "backend", None) or initial.get("backend") or cfg.get("default_backend", "kaggle")
    state = load_state(backend) if getattr(args, "backend", None) else initial
    model_key = getattr(args, "model", None) or state.get("model") or cfg.get("default_model") or catalog.DEFAULT_MODEL
    model = catalog.get_model(model_key)
    alias = state.get("active_alias") or model["ollama_alias"]
    if backend == "local":
        base = state.get("base_url") or provider_base_url(cfg, "local") or local_base_url(cfg)
        return base.rstrip("/"), {"Content-Type": "application/json"}, alias
    base = state.get("tunnel_url") or provider_base_url(cfg, "kaggle")
    if not base and state.get("provider_url"):
        base = state["provider_url"]
    if not base:
        raise RuntimeError("no Kaggle tunnel URL in state; run sync or start first")
    if base.endswith("/v1"):
        base = base[:-3]
    token_file = expand_path(cfg["opencode"].get("kaggle_token_file", "~/.config/opencode/kaggle-token"))
    token = token_file.read_text().strip()
    return base.rstrip("/"), {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}, alias


def _get_json(url: str, headers: dict, data: dict | None = None, timeout: float = 60):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers=headers,
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _native_stream(base: str, headers: dict, model: str, prompt: str, *, think: bool = False, num_predict: int = 64, label: str = "native") -> dict:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "think": think,
        "options": {"num_predict": num_predict},
    }
    req = urllib.request.Request(base + "/api/chat", data=json.dumps(payload).encode(), headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    t0 = time.perf_counter()
    arrivals: list[tuple[float, int]] = []
    content: list[str] = []
    final = None
    with opener.open(req, timeout=900) as r:
        for raw in r:
            now = time.perf_counter()
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            msg = json.loads(line)
            text = ""
            if msg.get("message"):
                text = msg["message"].get("content") or ""
            arrivals.append((now - t0, len(text)))
            if text:
                content.append(text)
            if msg.get("done"):
                final = msg
    total = time.perf_counter() - t0
    token_arr = [t for t, n in arrivals if n > 0]
    gaps = [token_arr[i] - token_arr[i - 1] for i in range(1, len(token_arr))]
    out = {
        "label": label,
        "wall_total_s": round(total, 3),
        "first_token_s": round(token_arr[0], 3) if token_arr else None,
        "output_chars": len("".join(content)),
        "chunks": len(token_arr),
    }
    if final:
        pe = final.get("prompt_eval_count") or 0
        ev = final.get("eval_count") or 0
        pe_s = (final.get("prompt_eval_duration") or 0) / 1e9
        ev_s = (final.get("eval_duration") or 0) / 1e9
        out.update(
            {
                "done_reason": final.get("done_reason"),
                "load_s": round((final.get("load_duration") or 0) / 1e9, 3),
                "prompt_tokens": pe,
                "prompt_eval_s": round(pe_s, 3),
                "prefill_tok_s": round(pe / pe_s, 2) if pe_s else None,
                "eval_tokens": ev,
                "eval_s": round(ev_s, 3),
                "decode_tok_s": round(ev / ev_s, 2) if ev_s else None,
                "overhead_s": round(total - (final.get("total_duration") or 0) / 1e9, 3),
            }
        )
    if gaps:
        s = sorted(gaps)
        out["gap_ms"] = {
            "p50": round(statistics.median(s) * 1000, 1),
            "p95": round(s[int(0.95 * (len(s) - 1))] * 1000, 1),
            "max": round(max(s) * 1000, 1),
            "over_100ms": sum(g > 0.1 for g in gaps),
            "over_500ms": sum(g > 0.5 for g in gaps),
        }
    return out


def _openai_stream(base: str, headers: dict, model: str, prompt: str, *, num_predict: int = 64) -> dict:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": num_predict,
        "reasoning_effort": "none",
    }
    req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(payload).encode(), headers={**headers, "Accept": "text/event-stream"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    t0 = time.perf_counter()
    events: list[tuple[float, int, int]] = []
    content: list[str] = []
    usage = None
    t_done = None
    with opener.open(req, timeout=900) as r:
        while True:
            raw = r.readline()
            if not raw:
                break
            now = time.perf_counter()
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data: "):
                continue
            data = line[6:]
            if data == "[DONE]":
                t_done = now - t0
                continue
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                continue
            if msg.get("usage"):
                usage = msg["usage"]
            choices = msg.get("choices") or []
            if choices:
                delta = choices[0].get("delta") or {}
                rc = delta.get("reasoning") or delta.get("reasoning_content") or ""
                cc = delta.get("content") or ""
                if rc or cc:
                    events.append((now - t0, len(rc), len(cc)))
                    if cc:
                        content.append(cc)
    total = time.perf_counter() - t0
    gaps = [events[i][0] - events[i - 1][0] for i in range(1, len(events))]
    out = {
        "wall_total_s": round(total, 3),
        "done_s": round(t_done, 3) if t_done else None,
        "first_data_s": round(events[0][0], 3) if events else None,
        "data_events": len(events),
        "output_chars": len("".join(content)),
        "usage": usage,
    }
    if gaps:
        s = sorted(gaps)
        out["gap_ms"] = {
            "p50": round(statistics.median(s) * 1000, 1),
            "p95": round(s[int(0.95 * (len(s) - 1))] * 1000, 1),
            "max": round(max(s) * 1000, 1),
            "over_100ms": sum(g > 0.1 for g in gaps),
            "over_500ms": sum(g > 0.5 for g in gaps),
        }
    if events and t_done and usage and usage.get("completion_tokens"):
        ntok = usage["completion_tokens"]
        window = t_done - events[0][0]
        out["client_decode_tok_s"] = round(ntok / window, 2) if window > 0 else None
    return out


def cmd_bench(cfg: dict, args) -> int:
    try:
        base, headers, alias = _endpoint(cfg, args)
    except Exception as exc:
        warn(str(exc))
        return 1
    print(f"Endpoint: {base}")
    print(f"Model alias: {alias}")
    try:
        ps = _get_json(base + "/api/ps", headers)
        print("Loaded:", json.dumps(ps)[:1200])
    except Exception as exc:
        print(f"ps error: {exc}")
    results = {"endpoint": base, "model_alias": alias, "tests": []}
    prompt = "Count from 1 to 60, separated by spaces. Output only the numbers."
    n_predict = int(getattr(args, "tokens", 64) or 64)
    native = _native_stream(base, headers, alias, prompt, num_predict=n_predict, label="short native")
    results["tests"].append(native)
    print("\nNative:", json.dumps(native), flush=True)
    try:
        oai = _openai_stream(base, headers, alias, prompt, num_predict=n_predict)
        results["tests"].append({"label": "short openai", **oai})
        print("OpenAI SSE:", json.dumps(oai), flush=True)
    except Exception as exc:
        print(f"OpenAI SSE failed: {type(exc).__name__}: {exc}", flush=True)
    if not getattr(args, "fast", False):
        for words in (500, 1000):
            p = "Read this text and reply with exactly OK:\n" + ("word " * words).strip()
            r = _native_stream(base, headers, alias, p, num_predict=8, label=f"prefill words={words}")
            results["tests"].append(r)
            print(f"Prefill {words} words:", json.dumps(r), flush=True)
    if getattr(args, "json", False):
        print(json.dumps(results, indent=2))
    return 0
