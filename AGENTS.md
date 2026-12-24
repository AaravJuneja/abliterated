# abliteratedctl

Serve abliterated models on Kaggle 2x Tesla T4 or a local PC through Ollama, then sync the selected model into OpenCode. Kaggle is the default backend. The model comparison lives in `docs/MODEL_CARD.md` and is split into Kaggle and local sections.

## Layout

- `abliteratedctl/catalog.py`: model registry. Each model has its Ollama ref and alias, renderer, parser, sampler params, context defaults, capabilities, variants, backend support, engine env, best-use tags, and source URLs.
- `abliteratedctl/notebook_template.py`: generates the Kaggle notebook for a selected model and engine. Setup prefers `uv pip install --system` and falls back to pip only if uv cannot be installed.
- `abliteratedctl/kaggle_backend.py`: push, watcher, tracker, sync, status, logs, and browser-backed session cancel for Kaggle.
- `abliteratedctl/local_backend.py`: dedicated local Ollama server on port 11435, model pull and alias creation, warmup, VRAM spill warning, and local provider sync.
- `abliteratedctl/opencode_config.py`: lossless provider block replace and remove in `~/.config/opencode/opencode.json`, plus non-fatal `opencode reload`.
- `abliteratedctl/bench.py`: prefill, decode, first-token, and streaming-gap audit against the active endpoint.
- `abliteratedctl/cli.py`: command entry points and argument parsing.
- `abliteratedctl/util.py`: config, state, kaggle slug resolution, and subprocess helpers.
- `bin/abliteratedctl`, `bin/qwen38ctl`: repo launchers. `qwen38ctl` sets the default model to Qwen3.8-27B abliterated.
- `docs/MODEL_CARD.md`: inline-linked comparison split into Kaggle 2x T4 and Local PC. Every model name links to its repository or benchmark source.
- `tests/`: stdlib unittest coverage for catalog fields, notebook compilation, and OpenCode provider round trips.
- `config.example.json`: example config.

Runtime files stay outside the repo: `~/.config/abliteratedctl/config.json`, `~/.local/state/abliteratedctl/`, and `~/.local/share/abliteratedctl/kaggle/`. The generated Kaggle notebook contains the bearer token and is gitignored. Never commit it, `kaggle-token`, `.env`, `.qwen38ctl/`, `.abliteratedctl/`, `.venv/`, or state files.

## Commands

```sh
uv sync
uv run python -m unittest discover -s tests -v
uv run python -m abliteratedctl models
uv run python -m abliteratedctl doctor
uv tool install .
```

There is no linter configured. The test suite compiles the generated Kaggle notebook for every model with a Kaggle engine config and checks that catalog entries carry at least one source URL. Run the tests before every push.

Live checks against the active endpoint:

```sh
./bin/abliteratedctl status
./bin/abliteratedctl bench --fast
```

Never commit while `.qwen38ctl/` legacy state is being written by an old watcher.

## Rules

- **uv over pip.** Use `uv` for Python package management, docs, and local tooling. `uv tool install .` is the install path; tests use `uv run`. The generated Kaggle setup cell uses uv first and keeps a pip fallback only when uv cannot be installed.
- **Secrets never leave.** Do not print the bearer token, the contents of `~/.config/opencode/kaggle-token`, or a generated notebook with the token embedded. Redact tokens in logs and command output.
- **Sources are inline.** Every model row in `docs/MODEL_CARD.md` must have a hyperlink on the model name to its Hugging Face repo or benchmark source. Do not add a trailing sources list to the model card. Every catalog model must keep a non-empty `sources` array. Check model facts with web search, official model cards, or the Hugging Face API before changing them.
- **Keep the card split.** `docs/MODEL_CARD.md` stays in two parts: Kaggle 2x T4 first, Local PC second. Kaggle picks favor Qwen3.8-27B for all-round agent work and Qwen3.6-35B-A3B Heretic for speed. Local picks are grouped by GPU memory.
- **Default backend is Kaggle.** `start` uses Kaggle unless `--backend local` or config says otherwise. Local uses provider `local`; Kaggle keeps provider `kaggle` so existing OpenCode sessions keep working.
- **Engine rules.** Dense Qwen3.8 on Kaggle uses tensor split with `LLAMA_ARG_FIT=off`, `LLAMA_ARG_N_GPU_LAYERS=99`, and `LLAMA_SHARE_COMPUTE_BUFFERS=0`, with a layer-split fallback. MoE models and Gemma 4 use layer split with `LLAMA_ARG_FIT=on` and `LLAMA_ARG_FIT_TARGET=256`. Do not enable MTP on a model unless the GGUF has an embedded MTP head and `/api/ps` shows `size_vram == size`.
- **Local fit warnings.** `local start` refuses models below `min_vram_gb` unless `--allow-partial` is passed. After warmup it warns if `/api/ps` shows CPU spill. Do not claim full GPU placement without `/api/ps`.
- **Registry changes.** A new model needs: catalog entry with sources, renderer/parser, sampler params, context defaults, capabilities, variants, backend engine config, README or model card mention, and a green test run.
- **OpenCode sync.** Provider edits must parse as JSON and preserve unrelated providers. Reload failures warn but do not fail a start after a valid config write.
- **Tone and comments.** Direct and boring. Comments only for a non-obvious reason, constraint, or upstream quirk. No em or en dashes in authored prose.

## Git

- Lowercase Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`. Imperative, short summaries.
- Small logical commits straight to `main`. Push periodically with `gh`.
- Check `git diff --cached --stat` before every commit. Never commit secrets, generated notebooks, `.venv/`, or state directories. No AI attribution trailers.
