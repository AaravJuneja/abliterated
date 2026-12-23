# abliteratedctl

Serve abliterated models through OpenCode on Kaggle or a local PC, with one command for start, stop, status, sync, logs, wait, and throughput audit.

Kaggle is the default backend. A local PC backend is available with `--backend local`.

Model comparison and best-use-case picks: [docs/MODEL_CARD.md](docs/MODEL_CARD.md).

## Features

- Multi-model catalog with 11 current abliterated builds and per-model engine settings.
- Kaggle backend on 2x T4 by default, with optional tensor split for dense Qwen3.8 and safe layer split for MoE models.
- Local PC backend using Ollama, with model pull, alias creation, GPU fit warnings, and OpenCode provider sync.
- OpenCode provider management for `kaggle` and `local` providers with model-specific tools, vision, thinking, and variants.
- `bench` command that audits prefill speed, decode speed, first-token latency, and streaming chunk gaps.
- Automatic OpenTunnel setup, bearer-token auth proxy, idle auto-stop, and browser-backed Kaggle session cancel.
- Config file and environment overrides for Kaggle slug, model, backend, ports, and OpenCode paths.

## Install

Requires Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```sh
uv tool install .
```

The Kaggle notebook setup also prefers `uv pip install --system` and falls back to pip only if uv cannot be installed.

Other prerequisites depend on the backend:

- Kaggle: `kaggle` CLI authenticated, `browse` CLI for session cancellation, `opencode` CLI, and a browser with your Kaggle login.
- Local PC: `ollama` installed locally, `opencode` CLI, and optional NVIDIA drivers for GPU use.

## Quick start

List models:

```sh
abliteratedctl models
```

Check tools and configuration:

```sh
abliteratedctl doctor
```

Write a config file if you want to pin your Kaggle slug:

```sh
abliteratedctl init --kaggle-slug your-user/your-kernel --default-model qwen38-27b-abliterated
```

Start the default Kaggle model:

```sh
abliteratedctl start
```

The default backend is Kaggle and the default model is `qwen38-27b-abliterated`. On READY, the tool updates the `kaggle` provider in `~/.config/opencode/opencode.json` and reloads OpenCode.

Watch the queue and setup logs in the foreground:

```sh
abliteratedctl start --wait
```

Check status, logs, and throughput:

```sh
abliteratedctl status
abliteratedctl logs -n 120
abliteratedctl bench --fast
```

Stop the session:

```sh
abliteratedctl stop
```

`stop` uses the Kaggle web session API through a temporary Brave tab because the public Kaggle API token cannot cancel kernel sessions. If Brave was not running, the tool launches it and closes it again after cancelling.

## Switch models on Kaggle

```sh
abliteratedctl start qwen36-35b-a3b-heretic --context 131072 --wait
```

If a Kaggle session is already active with a different model or context, stop it first or pass `--replace`:

```sh
abliteratedctl start gemma4-31b-heretic --replace --wait
```

Models with MTP support have an optional alias. Enable it only after checking VRAM placement with `/api/ps`:

```sh
abliteratedctl start qwen38-27b-abliterated --mtp
```

## Local PC backend

Use `--backend local` to serve on a dedicated local Ollama instance, port 11435 by default:

```sh
abliteratedctl start qwen35-4b-heretic --backend local --context 32768
```

The local provider is named `local` in OpenCode and points at `http://127.0.0.1:11435/v1`. The tool pulls the model, creates aliases, warms it up, warns if VRAM spills to CPU, and reloads OpenCode.

```sh
abliteratedctl status --backend local
abliteratedctl bench --backend local --fast
abliteratedctl stop --backend local
```

The default local model list includes small to medium models that fit 4GB to 24GB cards, plus `qwen4-35b-a3b-heretic` for 48GB setups. `qwen38-flash-next-abliterated-v2` is listed as a reference model because it needs 96GB or more memory.

## Commands

| Command | Purpose |
| --- | --- |
| `models [--json]` | List catalog models, sizes, contexts, backends, and best use cases. |
| `start [MODEL] [--backend kaggle|local] [--context N] [--mtp|--no-mtp] [--replace] [--wait]` | Start or switch the active model. Kaggle is the default backend. |
| `stop [--backend kaggle|local] [--dry-run]` | Stop the active session and remove its OpenCode provider. |
| `status [--backend kaggle|local]` | Show process or kernel state, model, context, tunnel or base URL, provider, and health. |
| `sync [URL] [--backend kaggle|local]` | Re-check the endpoint and rewrite the OpenCode provider block. |
| `logs [-n N] [--backend kaggle|local]` | Show recent watcher, kernel, or local Ollama logs. |
| `wait [--wait-limit N]` | Watch an active Kaggle session and configure OpenCode on READY. |
| `bench [--backend kaggle|local] [--tokens N] [--fast] [--json]` | Measure prefill, decode, first-token latency, and streaming gaps. |
| `engine-restart --env KEY=VALUE` | Restart Ollama on Kaggle with whitelisted engine overrides through the authenticated admin endpoint. |
| `init [--force]` | Write the config file. |
| `doctor` | Check local tools, config, state, GPU, and Kaggle slug. |

## Configuration

Config lives at `~/.config/abliteratedctl/config.json`. See [config.example.json](config.example.json).

Useful environment variables:

- `ABLITERATED_BACKEND`: `kaggle` or `local`.
- `ABLITERATED_MODEL`: default model key.
- `ABLITERATED_KAGGLE_SLUG`: override `kaggle.slug`.
- `ABLITERATED_CONFIG_DIR`, `ABLITERATED_STATE_DIR`, `ABLITERATED_DATA_DIR`: override XDG paths.

The Kaggle token file defaults to `~/.config/opencode/kaggle-token`. Do not commit token files, generated notebooks, or state directories. The generated notebook contains the bearer token and is written under `~/.local/share/abliteratedctl/kaggle/` by default.

## OpenCode reasoning variants

The OpenCode provider exposes model-specific variants:

- Qwen3.8: `none`, `low`, `medium`, `xhigh`.
- Qwen3.6 and Qwen3.5: `none`, `thinking`.
- Gemma 4: `none`, `thinking`.
- Qwen4: `none`, `low`, `high`, `xhigh`.

Use `/thinking` in the OpenCode TUI, or pass a variant explicitly:

```sh
opencode run --model 'kaggle/qwen38-27b-abliterated#none' "Reply with exactly PONG"
opencode run --model 'local/qwen35-4b-heretic#none' "Reply with exactly PONG"
```

`high` is intentionally not exposed for Qwen3.8 because Ollama silently treats it as `medium`. `xhigh` is the real highest Qwen3.8 level.

## Safety and licenses

Abliterated models answer more requests but can still refuse, loop, or produce harmful content. You are responsible for your use of these models and for following each base model license. Some models use Apache 2.0, while Qwen3.8-Flash-Next uses the Qwen Community License 1.0.

## Development

```sh
uv sync
uv run python -m unittest discover -s tests -v
```

## References for tool behavior

These sources back the engine and provider choices used by `abliteratedctl`:

- OpenTunnel architecture and latency: https://github.com/anomalyco/opentunnel/blob/master/docs/server.md and https://github.com/anomalyco/opentunnel/issues/114
- OpenTunnel custom CA support: https://github.com/anomalyco/opentunnel/blob/master/crates/opentunnel/README.md
- Ollama OpenAI compatibility and reasoning fields: https://docs.ollama.com/api/openai-compatibility
- Ollama thinking controls and model levels: https://docs.ollama.com/capabilities/thinking
- Ollama Modelfile parameters including `draft_num_predict`: https://docs.ollama.com/modelfile
- Ollama MTP VRAM spill on long context: https://github.com/ollama/ollama/issues/18186
- Ollama `LLAMA_ARG_FIT_TARGET` and layer spill: https://github.com/ollama/ollama/issues/20114
- Ollama Qwen3.8 renderer defaults and model parameters: https://ollama.com/library/qwen3.8:27b and https://github.com/ollama/ollama/blob/main/model/renderers/renderer.go
- Ollama Qwen3.6 renderer and parser mapping: https://github.com/ollama/ollama/pull/16398
- Ollama Gemma 4 renderer and parser support: https://github.com/ollama/ollama/blob/main/model/renderers/gemma4.go and https://github.com/ollama/ollama/blob/main/model/parsers/gemma4.go
- Ollama Qwen4 renderer and parser support: https://github.com/ollama/ollama/blob/main/model/renderers/qwen4.go
- llama.cpp tensor split, fit mode, and quantized KV support: https://github.com/ggml-org/llama.cpp/blob/master/docs/multi-gpu.md and https://github.com/ggml-org/llama.cpp/pull/23792
- llama.cpp tensor split with MTP shared compute buffer regression: https://github.com/ggml-org/llama.cpp/pull/34863 and https://github.com/ggml-org/llama.cpp/pull/35039
- llama.cpp Qwen3.8 MTP tensor split performance: https://github.com/jimoto-no-llm/bench-of-us/blob/main/report/2026-09-26_084514_comparing_split_modes_and_quantizations_of_qwen3.8_27b_on_4x_tesla_t4.md
- OpenCode model aliases and variants: https://opencode.ai/docs/models/
- OpenCode session API: https://opencode.ai/docs/build/api and https://opencode.ai/v2/openapi.json
- Model metrics and comparisons: see [docs/MODEL_CARD.md](docs/MODEL_CARD.md)

## License

MIT
