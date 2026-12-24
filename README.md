# abliteratedctl

Serve abliterated models through OpenCode on Kaggle or a local PC, with one command for start, stop, status, sync, logs, wait, and throughput audit.

Kaggle is the default backend. A local PC backend is available with `--backend local`.

Model comparison and best-use-case picks: [docs/MODEL_CARD.md](docs/MODEL_CARD.md).

## Features

- Multi-model catalog with 12 abliterated builds, including 11 runnable models and one reference model, with per-model engine settings.
- Kaggle backend on 2x T4 by default, with tensor split for dense Qwen3.8 models, layer split for MoE and Gemma 4 models, and automatic layer-split fallback for Qwen3.8.
- Local PC backend using Ollama, with model pull, alias creation, GPU fit warnings, and OpenCode provider sync.
- OpenCode provider management for `kaggle` and `local` providers with model-specific tools, vision, thinking, and variants.
- `bench` command that audits prefill speed, decode speed, first-token latency, and streaming chunk gaps.
- Automatic OpenTunnel setup, bearer-token auth proxy, idle auto-stop, and browser-backed Kaggle session cancel.
- Detached Kaggle watcher plus a `track` command for monitored shells that exits on READY or failure.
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
| `start [MODEL] [--backend kaggle|local] [--context N] [--mtp|--no-mtp] [--replace] [--wait] [time-limit flags] [--no-input]` | Start or switch the active model. Kaggle is the default backend. Prompts for time limits on a terminal unless `--no-input` is passed. |
| `stop [--backend kaggle|local] [--dry-run]` | Stop the active session and remove its OpenCode provider. |
| `status [--backend kaggle|local]` | Show process or kernel state, model, context, tunnel or base URL, provider, and health. |
| `sync [URL] [--backend kaggle|local]` | Re-check the endpoint and rewrite the OpenCode provider block. |
| `logs [-n N] [--backend kaggle|local]` | Show recent watcher, kernel, or local Ollama logs. |
| `wait [--wait-limit N]` | Watch an active Kaggle session and configure OpenCode on READY. |
| `track [--interval SECONDS] [--timeout DURATION]` | Follow the detached Kaggle watcher; exit 0 on READY with provider sync, or non-zero if the watcher dies, the kernel errors, or tracking times out. |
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

## Time limits

On an interactive terminal, `start` asks for every time limit that applies to the chosen backend. Suggested defaults come from [Kaggle Notebooks limits](https://www.kaggle.com/docs/notebooks), [Kaggle GPU quota guidance](https://www.kaggle.com/docs/efficient-gpu-usage), the [15 December 2026 Kaggle queue update](https://www.kaggle.com/discussions/product-feedback/766456), and [Ollama's load timeout defaults](https://github.com/ollama/ollama/blob/main/envconfig/config.go):

| Limit | Config key | Suggested | Why and when to adjust |
| --- | --- | --- | --- |
| Kaggle kernel timeout | `kaggle.timeout_seconds` | `12h` (43200s) | Kaggle allows up to 12 hours execution time for CPU and GPU sessions, and 9 hours for TPU sessions. Use a shorter value for shorter jobs. |
| Notebook max runtime | `kaggle.max_runtime_seconds` | `11h45m` (42300s) | Exits the notebook loop cleanly 15 minutes before Kaggle's hard 12-hour cap. Must not exceed the kernel timeout. |
| Idle shutdown | `kaggle.idle_limit_seconds` | `30m` (1800s) | This is the tool's own no-request timer, separate from Kaggle's editing idle limit. Kaggle's docs list a 20-minute editing idle timeout while its GPU guidance warns interactive sessions can stay active until a 60-minute idle timeout. A 30-minute default releases the GPU during gaps before the 60-minute window; lower it to 15 to 20 minutes if conserving the roughly 30-hour weekly GPU quota matters more than avoiding cold starts. |
| Queue/setup wait limit | `kaggle.scheduler_timeout_seconds` | `2h` (7200s) | Covers queue time, model download, and warmup. Kaggle warns that free GPUs can queue during busy periods, and its December 2026 update notes API runs may sit in `QUEUED` without a banner. Raise it to `4h` during heavy queue periods. |
| Model load timeout | `local.load_timeout_seconds` | `20m` (1200s) | Local warmup waits this long for the first response. Ollama's `OLLAMA_LOAD_TIMEOUT` defaults to 5 minutes of stall detection, which is tighter than a large cold local load often needs; 20 minutes gives headroom, then fails clearly. |

Answers accept seconds or durations such as `12h`, `30m`, or `1h30m`; Enter keeps the suggested value. Choices are saved to the config file. Pass `--kernel-timeout`, `--max-runtime`, `--idle-limit`, `--scheduler-timeout`, or `--load-timeout` to set a limit directly, and `--no-input` to accept config or defaults without prompting. Non-interactive runs never prompt. Kaggle rejects kernel timeouts above 12 hours, and max runtime cannot exceed the kernel timeout.

## Monitoring and recovery

On Kaggle, `start` pushes the generated notebook and launches a detached watcher (`python3 -m abliteratedctl _watch`). The watcher polls Kaggle, streams kernel logs, writes the OpenCode `kaggle` provider on READY, and records runtime state under `~/.local/state/abliteratedctl/` (`state.json`, `kaggle_watch.pid`, `kaggle_watch.log`, and `kaggle_kernel.log`).

To keep a visible monitor in a terminal or monitored background shell, run:

```sh
abliteratedctl track
```

`track` polls state every 10 seconds by default (`--interval` to change), prints status changes, and emits a heartbeat every 5 minutes. It exits 0 only when `READY` state includes both `tunnel_url` and `provider_url`, so a provider-sync failure cannot look like success. It exits non-zero if the watcher is no longer running, the kernel reaches `ERROR` or another terminal status, or `--timeout` expires. Running `track` in a tracked background shell therefore turns watcher failures into a visible notification.

The local backend starts synchronously and does not need `track`. Runtime state and logs stay outside the repository; the tracker code is part of `abliteratedctl` and ships with the package.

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

## Non-agentic work and live web data

For writing, research, quick Q&A, roleplay, or other non-agentic work that needs current web data, use a hosted uncensored API with built-in web search instead of waking a Kaggle or local GPU session. Prices below were checked on 24 December 2026; check each provider console for current rates. Site model IDs are shown next to their underlying base model.

### Abliterator.ai

- [`deepseek-v4.1-flash-abliterated`](https://abliterator.ai/models/deepseek-v4.1-flash-abliterated) is an abliterated [logitshq build](https://huggingface.co/logitshq/DeepSeek-V4.1-Flash-Abliterated) of [DeepSeek V4.1 Flash 1214](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214) (`deepseek-ai/DeepSeek-V4.1-Flash-1214`). 1M context, 393,216 max output, text and image. $0.12 in, $0.019 cached, $0.45 out per 1M.
- [`kimi-k3.1-pro-abliterated`](https://abliterator.ai/models/kimi-k3.1-pro-abliterated) is an abliterated [logitshq build](https://huggingface.co/logitshq/Kimi-K3.1-Pro-Abliterated) of [Moonshot AI Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro) (`moonshotai/Kimi-K3.1-Pro`). 1M context, 262,144 max output, text and image. $4 in, $0.40 cached, $15 out per 1M.

**Pointer:** This is the best first stop for non-agentic live-web work. Hosted search is $0.006 per charged search plus tokens across Chat Completions, Responses, and Anthropic Messages. There is a free playground, $5 Google sign-up credit, and zero retention. Use DeepSeek V4.1 Flash Abliterated for almost everything; use Kimi K3.1 Pro Abliterated only when hard reasoning is worth the higher price.

### Abliteration.ai

- [`abliterated-model-large-flash-v2`](https://docs.abliteration.ai/models) is an abliterated [DeepSeek V4.1-Flash-1214](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214). 1M context, 262,144 max output, text and image. $1 in, $0.10 cached, $2 out per 1M.
- [`abliterated-model-large-flash`](https://docs.abliteration.ai/models) is an abliterated [DeepSeek V4.1-Flash-1017](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017). 1M context, text and image. $1 in, $0.10 cached, $2 out per 1M.
- [`abliterated-model-large-v2`](https://abliteration.ai/blog/introducing-abliterated-model-large-v2) is an abliterated [GLM-5.3](https://huggingface.co/zai-org/GLM-5.3) from Z.ai. 1M context, 999,990 max output, text only. $3 in, $0.30 cached, $5 out per 1M. Reasoning cannot be disabled on this model.
- [`abliterated-model`](https://abliteration.ai/models/abliterated-model) is a general-purpose abliterated model whose base is not publicly named by the provider. 256K context, 262,134 max output, text and image. $1 in, $0.10 cached, $3 out per 1M.
- [`abliterated-model-large`](https://abliteration.ai/blog/introducing-abliterated-model-large) is the deprecated abliterated [GLM 5.2](https://huggingface.co/zai-org/GLM-5.2) model. 1M context, text only. $3 in, $0.30 cached, $5 out per 1M.
- [`arlen-1`](https://abliteration.ai/blog/introducing-arlen-1) is a 2.7T [Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro) base that was abliterated and then trained with reinforcement learning for long-horizon security work. 1M context, text and image, Global region only. $3 in, $0.30 cached, $10 out per 1M.

**Pointer:** Use this provider specifically if you want Abliteration.ai's brand, Policy Gateway, or GLM-5.3 hosting. Web search and citations cost $0.008 per search on Chat Completions, Responses, and Anthropic Messages; web fetch is Anthropic Messages only. Prompts and responses are not stored by default. Prefer the named-base Flash or Large v2 models over `abliterated-model` if provenance matters, and note that `arlen-1` is tuned for security work rather than general writing.

### Venice AI

- [`venice-uncensored-1-2`](https://docs.venice.ai/models/venice-uncensored-1-2) is [Dolphin-Mistral-24B-Venice-Edition](https://huggingface.co/cognitivecomputations/Dolphin-Mistral-24B-Venice-Edition), a Dolphin fine-tune of [Mistral Small 24B Instruct 2501](https://huggingface.co/mistralai/Mistral-Small-24B-Instruct-2501) in the Mistral 3.2 24B lineage. 128K context, 8K max output, vision and tools, Private mode. $0.20 in and $0.90 out per 1M at standard rates.
- [`deepseek-v4-1-flash-1017-uncensored`](https://docs.venice.ai/models/deepseek-v4-1-flash-1017-uncensored) is an abliterated [DeepSeek V4.1 Flash 1017](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017). 1M context, vision and reasoning, Private mode. The pricing page lists $0.165 in and $0.66 out per 1M; some model pages list $0.33 and $1.32, so verify in the console.
- [`deepseek-v4-1-flash-1214-unrestricted`](https://docs.venice.ai/models/overview) is [DeepSeek V4.1 Flash 1214](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214). 1M context, Private mode. The pricing page lists $0.075 in and $0.30 out per 1M.
- [`glm-5-3-flash-uncensored`](https://docs.venice.ai/models/glm-5-3-flash-uncensored) is an abliterated FP8 build by dealignai of [Z.ai GLM-5.3 Flash](https://huggingface.co/zai-org/GLM-5.3-Flash) (320B total, 18B active MoE). 1M context, vision, Private mode. About $0.17 in and $0.55 out per 1M.
- [`obliteratus-kimi-k3-1-pro`](https://docs.venice.ai/models/obliteratus-kimi-k3-1-pro) is an OBLITERATUS 50/50 blend of [Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro) variants (2.8T MoE, 104B active). 1M context, 128K max output, vision, Private mode. Standard pricing is $2 in and $10 out per 1M; the $1 and $5 promotion ended 23 December 2026.
- [`qwen-3-6-plus`](https://docs.venice.ai/models/qwen-3-6-plus-uncensored) is Qwen 3.6 Plus Uncensored from Alibaba. 1M context, 66K max output. $0.3125 in and $1.875 out per 1M. Anonymized mode, not Private.
- [`venice-uncensored-role-play`](https://docs.venice.ai/models/venice-role-play-uncensored) is a roleplay fine-tune with open weights listed by Venice at [dphnAI/24B-3.2-RP-K2-final](https://huggingface.co/dphnAI/24B-3.2-RP-K2-final), though that repository required access on 24 December 2026. 128K context, 4K max output, Private mode. $0.25 in and $1.00 out per 1M.

**Pointer:** Venice is the best pick for private creative writing, roleplay, and multimodal chat with current data. Web search via `enable_web_search` costs $0.01 per request and can return citations, with Brave, Google, or Exa backends. It has Private, TEE, and E2EE privacy modes, but check the mode per model: Qwen 3.6 Plus Uncensored is anonymized and may be retained by the serving provider.

### NanoGPT

- [`deepseek/deepseek-v4.1-flash-1214-uncensored`](https://nano-gpt.com/models/text/deepseek/deepseek-v4.1-flash-1214-uncensored) is a [DeepSeek V4.1 Flash 1214](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214) uncensored build. NanoGPT routes to Sable, OpenUncensored, DealignAI, or Heabsy builds depending on the route. 1M context, 256K max output, text and image, tools. The Sable page lists $0.165 in and $0.66 out per 1M; other routes start around $0.12 and $0.45.
- [`yetalabs/kimi-k3.1-pro-abliterated`](https://nano-gpt.com/models/text/yetalabs/kimi-k3.1-pro-abliterated) is YetaLabs' abliterated checkpoint of [Moonshot AI Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro). 1M context, 262K max output, text and image, tools, always reasons at low, high, or max effort. $1.40 in and $2.80 out per 1M, cache read $0.14.
- [`astorias/kimi-k3.1-pro-uncensored`](https://nano-gpt.com/models/text/astorias/kimi-k3.1-pro-uncensored) is Astorias' uncensored version of [Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro). 1M context, 131.1K max output, vision and tools. $2 in and $10 out per 1M.
- [`z-ai/glm-5.3-flash-uncensored`](https://nano-gpt.com/models/text/z-ai/glm-5.3-flash-uncensored) is an uncensored fine-tune of [Z.AI GLM-5.3 Flash](https://huggingface.co/zai-org/GLM-5.3-Flash). 1M context, vision. $0.20 in and $0.80 out per 1M.
- [`z-ai/glm-5.3-uncensored`](https://nano-gpt.com/models/text/z-ai/glm-5.3-uncensored) is an uncensored [GLM-5.3](https://huggingface.co/zai-org/GLM-5.3). 1M context. $0.55 in and $1.40 out per 1M.

**Pointer:** NanoGPT is the best single-account menu if you want many uncensored models and cheap web search. Use the `:online/brave`, `:online/linkup`, `:online/exa-fast`, or `:online/kagi` suffix, or the `/web_search` tool. Search pricing varies by engine: Kagi from about $0.002, Linkup standard about $0.006, Tavily about $0.008, Exa from about $0.005 plus per-page fees. Choose a ZDR route for sensitive prompts; content otherwise reaches whichever host serves that model.

### OpenUncensored

- [`deepseek-v4.1-flash-1214-uncensored`](https://openuncensored.com/models/deepseek-v4.1-flash-1214-uncensored) is an abliterated [DeepSeek V4.1 Flash 1214](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214). 1M context, ranked first on the OpenUncensored leaderboard at 60.9. $0.33 in, $0.015 cached, $1.32 out per 1M.
- [`kimi-k3.1-pro-uncensored`](https://openuncensored.com/models/kimi-k3.1-pro-uncensored) is an abliterated [Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro). 1M context, text only, ranked second at 60.8. $2.25 in and $4.50 out per 1M.
- [`ergo-uncensored`](https://openuncensored.com/models/ergo-uncensored) is an abliterated [Amazon Ergo](https://huggingface.co/Amazon-FMR/Ergo) from Amazon-FMR (1.1T total, 55B active). 1M context, text only, ranked third at 60.4. $1.10 in and $3.33 out per 1M.

**Pointer:** OpenUncensored is the best source for independent refusal and task scores across uncensored models. Its API does not include hosted web search: Responses and Anthropic server search tools are unavailable, so bring your own search through function calling. Its desktop app added search at about half a cent per search. Use it for model quality and refusal testing, not as the simplest built-in web-search API.

### OpenRouter

- [`cognitivecomputations/dolphin-mistral-24b-venice-edition`](https://openrouter.ai/venice/uncensored) is [Dolphin-Mistral-24B-Venice-Edition](https://huggingface.co/cognitivecomputations/Dolphin-Mistral-24B-Venice-Edition), a fine-tune of [Mistral Small 24B Instruct 2501](https://huggingface.co/mistralai/Mistral-Small-24B-Instruct-2501). 128K context, 8K max output. $0.20 in and $0.90 out per 1M.
- [`thedrummer/cydonia-24b-v4.1`](https://openrouter.ai/thedrummer/cydonia-24b-v4.1) is a creative fine-tune of [Mistral Small 3.2 24B](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506). 131K context. $0.30 in and $0.50 out per 1M.

**Pointer:** OpenRouter has a mature `openrouter:web_search` server tool, with Exa from about $0.007 per request, Parallel from about $0.001, Perplexity about $0.005, and Firecrawl from about $0.005 plus per-result fees. However, it has no abliterated frontier models and only two uncensored 24B fine-tunes as of 24 December 2026. Use it for breadth and fallback, not as the main uncensored pick.

**Bottom line:** Start with Abliterator.ai `deepseek-v4.1-flash-abliterated` for non-agentic web-grounded work. If you specifically want Abliteration.ai, use `abliterated-model-large-flash-v2`. Use Venice AI for private creative and roleplay work, NanoGPT for one-account model variety and cheap search, OpenUncensored for refusal benchmarks and its desktop app, and OpenRouter for general routing. Keep Kaggle and local backends for offline, private, or agentic work on your own hardware.

## References for tool behavior

These sources back the engine and provider choices used by `abliteratedctl`:

- Kaggle Notebooks session limit, idle timeout, and queue behavior: https://www.kaggle.com/docs/notebooks
- Kaggle weekly GPU quota and 60-minute interactive idle guidance: https://www.kaggle.com/docs/efficient-gpu-usage
- Kaggle queue update, 15 December 2026: https://www.kaggle.com/discussions/product-feedback/766456
- Kaggle CLI kernel timeout behavior: https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
- Ollama load timeout default: https://github.com/ollama/ollama/blob/main/envconfig/config.go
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
