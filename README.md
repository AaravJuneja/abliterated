# abliterated

Serve abliterated models through OpenCode on Kaggle or a local PC.

This repository is being generalized from a single-model Qwen3.8 control tool into `abliteratedctl`, a multi-model, multi-backend controller with a model comparison card.

## Status

Work in progress. The current `kaggle/qwen38ctl.py` is the working single-model Kaggle controller for Qwen3.8-27B abliterated.

## Planned features

- Model catalog with per-model engine settings, hardware fit, and variants.
- `--backend kaggle` by default, plus `--backend local` for a local PC.
- `start`, `stop`, `status`, `sync`, `logs`, `wait`, `bench`, and `models` commands.
- OpenCode provider sync with per-model reasoning variants.
- Model card comparing current top abliterated models and best use cases.
- Optional Kaggle tensor split for dense Qwen3.8 models and layer split for MoE models.

## License

MIT
