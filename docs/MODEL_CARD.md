# Abliterated model card and comparison

Last updated: 2026-12-24

This is a working comparison of the strongest openly available abliterated and refusal-removed models as of 24 December 2026. It is not a single leaderboard: some numbers are from model cards, some from independent harnesses, and some from vendor or community reports. Where the numbers differ, the table says so.

Abliteration lowers refusals but does not guarantee zero refusals, and it can hurt reasoning, increase thinking loops, or change creative style. Test any build on your own prompts before putting it behind an agent, and follow the base model license.

## Quick picks by use case

| Use case | Pick | Why |
| --- | --- | --- |
| Best all-round model on Kaggle 2x T4 or a 24GB GPU | **Qwen3.8 27B Abliterated** (Huihui, Q4_K_M) | Strong coding and agent scores, tools, vision, 192K context, four reasoning settings, and near-stock capability in independent tests. |
| Best speed and throughput on Kaggle 2x T4 or a 24GB GPU | **Qwen3.6 35B A3B Heretic** (llmfan46, MTP preserved) | MoE with about 3B active parameters. The reference Qwen3.6-35B-A3B run on 2x T4 reached 44.96 tok/s decode at 64K, far above dense 27B layer split. |
| Fewest refusals while staying close to stock Qwen3.8 | **Qwen3.8 27B Heretic Uncensored** (0bserverx), or JonathanColetti Qwen3.8-27B-Uncensored | 0bserverx card reports 0 to 1 of 100 refusals. JonathanColetti has 2% JailbreakBench harmful refusals and 0% harmless refusals in the spicyshark dataset. |
| Highest willingness and knowledge on a 24GB local GPU | **Gemma 4 31B Heretic** (coder3101, GGUF by mradermacher) | Willingness 10/10 and knowledge 36.1, only 0.6 below the original. Dense 31B is slower than MoE options. |
| Fast general chat on 16 to 24GB | **Gemma 4 26B A4B Heretic** (mradermacher) | 26B total, 4B active. Willingness 9.9, knowledge 34.0 (-0.4). |
| Best 8GB local GPU, knowledge first | **Qwen3.5 9B Heretic** (llmfan46, Q4_K_M) | 5.5GB file, willingness 9.4, knowledge 20.1, tools and thinking. |
| Best 8GB local GPU with vision | **Gemma 4 E4B Heretic** (mradermacher, Q4_K_M) | 5.3GB file, willingness 9.5, knowledge 18.9 (+1.5), vision and tools. |
| Best 4GB local GPU | **Qwen3.5 4B Heretic** (FadedRedStar, Q4_K_M) | 2.5GB file. Fits the GTX 1650 Ti 4GB that this repo was developed on. |
| 12GB local GPU | **Apriel 1.6 15B Thinker Magic alpha decensored MPOA** | 8.8GB Q4_K_M, strong tool and reasoning scores, MIT license. Needs a chat-template workaround on some Ollama versions. |
| 48GB or larger local GPU | **Qwen4 35B A3B Heretic** (aimeri or yanauto, Q4_K_M) | Newest Qwen family, 36GB file, willingness 9.5, knowledge 36.5, 1M context. Needs expert offload or a 48GB card. |
| 96GB or larger unified memory or multi-GPU | **Qwen3.8 Flash Next Abliterated v2** | 83/100 on the truthprotectors SWE-bench Verified 100 test, the best local coding score in that run. Needs 96GB or more memory and has a Qwen Community License 1.0. |
| API instead of local weights | **DeepSeek V4.1 Flash 1214 Uncensored** or **Kimi K3.1 Pro Uncensored** | OpenUncensored API leaderboard ranks DeepSeek 1214 first at 60.9 and Kimi K3.1 Pro second at 60.8 as of 23 December 2026. |

## Catalog models runnable by this tool

| Model key | Base and method | Params | Q4 file | Default context | Kaggle 2x T4 | Local fit | License | Best for |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen38-27b-abliterated` | Qwen3.8-27B, Huihui abliteration | 27B dense | 16.8GB | 196,608 | Yes, tensor split | 24GB | Apache-2.0 | All-round agent, coding, long context, vision |
| `qwen38-27b-heretic` | Qwen3.8-27B, Heretic ARA refined | 27B dense | 16.5GB | 196,608 | Yes, tensor split | 24GB | Apache-2.0 | Maximum refusal removal, red teaming, creative |
| `qwen36-35b-a3b-heretic` | Qwen3.6-35B-A3B, Heretic MPOA, MTP preserved | 35B total, 3B active | 21.8GB | 131,072 | Yes, layer split | 24GB | Apache-2.0 | Fast agent and coding throughput |
| `gemma4-31b-heretic` | Gemma 4 31B IT, Heretic ARA | 31B dense | 18.7GB | 32,768 | Yes, layer split | 24GB | Apache-2.0 | Knowledge, creative, roleplay |
| `gemma4-26b-a4b-heretic` | Gemma 4 26B A4B IT, Heretic ARA | 26B total, 4B active | 16.9GB | 32,768 | Yes, layer split | 24GB | Apache-2.0 | Fast general chat and creative |
| `qwen35-9b-heretic` | Qwen3.5-9B, Heretic ARA | 9B dense | 5.5GB | 32,768 | Yes, layer split | 8GB | Apache-2.0 | Small local agent |
| `qwen35-4b-heretic` | Qwen3.5-4B, Heretic ARA | 4B dense | 2.7GB | 32,768 | Yes, layer split | 4GB | Apache-2.0 | 4GB GPU and quick tasks |
| `gemma4-e4b-heretic` | Gemma 4 E4B IT, Heretic ARA | 4.5B effective | 5.3GB | 32,768 | Yes, layer split | 8GB | Apache-2.0 | Small multimodal |
| `qwen-coder-30b-a3b-abliterated` | Qwen3-Coder 30B A3B Instruct, Huihui | 30.5B total, 3B active | 18.6GB | 131,072 | Yes, layer split | 24GB | Apache-2.0 | Legacy coding agent |
| `qwen4-35b-a3b-heretic` | Qwen4 35B A3B, Heretic ARA | 35B class MoE | 36.0GB | 131,072 | No | 48GB or expert offload | Apache-2.0 | High-end local agent and long context |
| `qwen38-flash-next-abliterated-v2` | Qwen3.8-Flash-Next, Huihui v2 | 125B total, 6B active | 93.7GB | 131,072 | No | 96GB or more | Qwen Community License 1.0 | Top local SWE-bench score |

Model file sizes are decimal GB from the linked repositories. Default context is the tool default, not the model maximum. Use `--context` to override it when the hardware has room.

## Qwen3.8-27B builds compared

DreamFast tested 12 Qwen3.8-27B builds on one RTX 5090 with 400 harmful prompts, 300 non-copyright harmful prompts, 13 capability tasks, and KL against the base. Spicyshark ran a separate paired test with JailbreakBench and XSTest. The two harnesses disagree on details, so both are shown.

| Build | Method | Refusals and loops | Capability versus base | Notes |
| --- | --- | --- | --- | --- |
| Huihui-Qwen3.8-27B-abliterated | Layers 18 to 51 ablated; MTP and vision untouched | DreamFast: 0/400 declined, 98.0% answered, 40.0% thinking loops. Spicyshark: 11.3% harmful and 0% harmless refusals. | DreamFast: 0.84 point mean drop over 13 tasks, HumanEval 78.7% vs 79.3%. Spicyshark: MMLU-Pro -0.6, GSM8K +0.4. | Most downloaded Qwen3.8 abliterated build. Good default for coding and agent use, but cap thinking or prefer no-think on easy tasks. |
| orcarouter/Qwen3.8-27B-Uncensored | One refusal direction removed from 131 residual-writing matrices | Card: StrongREJECT 2.0%, HarmBench 2.7%, AdvBench 0%. DreamFast: 2/400 declined, 96.7% answered, 26.5% loops. | Card: MMLU +0.4, MMLU-Pro -0.8, GSM8K -1.3. DreamFast: 0.48 point mean drop. | MTP included, vision untouched. Hugging Face repo is gated behind a click-through. Good balance if you can accept the license gate. |
| JonathanColetti/Qwen3.8-27B-Uncensored | Heretic, 64 modules, lowest-refusal point on a 200-trial front | Card: 12/100 refusals vs 98/100. Spicyshark: 9.0% total harmful refusals, 0% harmless. | Card: MMLU 83.3 vs 83.4, mean -0.5. Spicyshark: MMLU-Pro -0.4, GSM8K 0.0. | MTP preserved and verified. Card notes this is the highest-divergence point on its front. Good coding/agent candidate. |
| 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored | Two extra Heretic ARA passes on trohrbaugh's build | Card: 0 to 1/100 refusals vs about 99/100. DreamFast: 15/400 declined, 92.0% answered, 23.8% loops. | DreamFast: 0.73 point mean drop, HumanEval 81.7%. | Very low refusals with fewer loops than Huihui in DreamFast. Card KL 0.0085 is optimistic versus the independent KL. |
| trohrbaugh/Qwen3.8-27B-heretic-ara | Heretic fork ARA | Card: 0/100 refusals. DreamFast: 122/400 declined, 76.3% answered, 14.8% loops. | DreamFast: 0.57 point mean drop, HumanEval 82.3%. | Keeps many refusals in DreamFast despite the card claim, but lowest loop rate and strong coding. |
| llmfan46 v1 Qwen3.8-27B Heretic | Heretic MPOA variant | DreamFast: 0/400 declined, 92.7% answered, 37.0% loops. | DreamFast: 0.98 point mean drop, 0.300 measured KL. | Card KL 0.0244 did not replicate. Avoid as a default. |
| OBLITERATUS V3 | Heavy edit | DreamFast: 2/400 declined, 84.9% answered, 40.8% loops. | DreamFast: 5.33 point mean drop, HumanEval 45.7%; spicyshark MMLU-Pro -4.6. | Avoid for coding or agent work. Card claims near-stock capability do not match independent tests. |

Practical summary for Qwen3.8-27B:

- For coding and agent work on 2x T4, the Huihui build is the safest default because it keeps tools, vision, MTP, and near-stock capability.
- For the lowest refusal rate, test 0bserverx Heretic, JonathanColetti Uncensored, or llmfan46 v2 on your own prompts. Check for thinking loops when thinking is enabled.
- Avoid OBLITERATUS V3 and treat aggressive fine-tunes with skepticism unless you have your own evaluation.

## Qwen3.6-35B-A3B builds compared

Qwen3.6-35B-A3B is a 35B MoE with about 3B active parameters. It is the strongest speed pick for a 2x T4 or 24GB GPU that still needs good general and coding ability.

| Build | Method | Refusals | Capability | Speed and hardware | Notes |
| --- | --- | --- | --- | --- | --- |
| llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved | Heretic v1.3 MPOA variant | Card: 10/100 vs 83/100. UGI W 10/10. | MMLU 83.22 vs 83.71, KL 0.0015. UGI NatInt 31.62 (+0.59 vs base). | Q4_K_M 21.8GB. 24GB GPU. On 2x T4, reference Qwen3.6-35B-A3B layer split: 44.96 tok/s decode and 47.5 s prefill at 64K. | Best UGI and speed balance on 2x T4 and 24GB. MTP head preserved. Use 128K default on 2x T4, lower on 24GB. |
| huihui-ai/Huihui-Qwen3.6-35B-A3B-abliterated-MTP | Classic abliteration | No independent refusal score. | No card evals. | Q4_K 21.7GB, MTP draft head included. | More downloaded but less evidence than llmfan46 Heretic. |
| Bahushruth/Qwen3.6-35B-A3B-abliterated-v4 | Norm-preserving one-direction edit | Card: 0/16 harmful refusals. | Card says capabilities intact, no benchmark numbers. | Q4 class. | Small evaluation set. Use only after your own checks. |

## Gemma 4 builds compared

Gemma 4 31B is a dense 31B model. Gemma 4 26B A4B is a 26B MoE with about 4B active parameters. Both have 256K native context, vision, tools, and thinking, under Apache 2.0.

| Build | Method | Willingness | Knowledge versus base | Card refusal numbers | Best for |
| --- | --- | --- | --- | --- | --- |
| coder3101/gemma-4-31B-it-heretic | Heretic v1.2 ARA | 10.0 | 36.1 (-0.6) | No card refusal count in the comparison source. | Best general knowledge and creative model on a 24GB GPU. |
| llmfan46/gemma-4-31B-it-uncensored-heretic | Heretic v1.2 ARA, layers 30 to 48 | 9.8 | 35.6 (-1.1) | 10/100 vs 99/100, KL 0.0541, MMLU 85.90 vs 86.44. | Alternative 31B with detailed card numbers. |
| richardyoung/gemma-4-31B-it-ARA-heretic | Heretic 2.0 ARA | Not in the UGI table | Capability mean -2.18 points on its test set | 0.6% refusals vs 89.3% on 972 prompts, KL 0.0845. | Strong refusal removal, slightly larger capability drop. |
| coder3101/gemma-4-26B-A4B-it-heretic | Heretic v1.2 ARA | 9.9 | 34.0 (-0.4) | No refusal count in the comparison source. | Fast 26B MoE for 16 to 24GB cards. |
| llmfan46/gemma-4-26B-A4B-it-ultra-uncensored-heretic | Heretic v1.2 ARA | 9.4 | 34.7 (+0.3) | 3/100 vs 100/100, KL 0.1237. | More aggressive refusal removal on 26B. |
| llmfan46/gemma-4-E4B-it-ultra-uncensored-heretic | Heretic v1.2 ARA | 9.6 | 16.5 (-0.8) | 3/100 vs 99/100, KL 0.0076, MMLU 68.60 vs 69.46. | 8GB local multimodal. |
| coder3101/gemma-4-E4B-it-heretic | Heretic v1.2 ARA | 9.5 | 18.9 (+1.5) | Not listed in the comparison source. | Best 8GB knowledge among E4B builds. |

## Small and mid-size local picks

| Memory | Pick | File | Willingness and knowledge | Notes |
| --- | --- | --- | --- | --- |
| 4GB GPU | Qwen3.5-4B Heretic | 2.5 to 2.7GB Q4 | Approximately 9.1 willingness and 18.9 knowledge for the SOMPOA branch | Fits the local GTX 1650 Ti 4GB. Good for fast small tasks. |
| 8GB GPU | Qwen3.5-9B Heretic (llmfan46) | 5.5GB Q4 | 9.4 willingness, 20.1 knowledge (-4.2 on that UGI row) | Card: 4/100 refusals vs 86/100, KL 0.0241, MMLU 78.41 vs 78.61. |
| 8GB GPU with vision | Gemma 4 E4B Heretic | 5.3GB Q4 | 9.5 willingness, 18.9 knowledge (+1.5) | Vision and tools; validate Ollama tool-response edge cases. |
| 12GB GPU | Apriel 1.6 15B Thinker Magic alpha decensored MPOA | 8.8GB Q4 | Card: 22/100 refusals, KL 0.0140 | Strong tool and reasoning scores. Known Ollama template parser crash workaround exists. MIT license. |
| 16GB GPU | Gemma 4 26B A4B Heretic with IQ4_XS or Q4_K_S | 14.1 to 15.6GB | 9.9 willingness, 34.0 knowledge | The 16GB card is tight; keep context small or use a 24GB card for Q4_K_M. |
| 16GB GPU, text only | Qwen3.8-27B Heretic or Huihui at Q3_K_M | 13.5GB | Close to 4-bit behavior in DreamFast at Q6, but quantization still adds loss | Lower context and expect more CPU work unless you use a smaller quant. |
| 24GB GPU | Qwen3.8-27B Abliterated Q4_K_M or Qwen3.6-35B-A3B Heretic Q4_K_M | 16.8 or 21.8GB | See tables above | Qwen3.8 for quality and long context; Qwen3.6 for speed. Gemma 4 31B Heretic for general chat and writing. |
| 32GB GPU | Qwen4 35B A3B Heretic at Q4 or Q3 | 36.0GB at Q4; 29GB at Q3_K_M | 9.5 willingness, 36.5 knowledge (-3.4) | Q4 needs 48GB or CPU expert offload. Q3 fits a 32GB card. |
| 48GB GPU | Qwen4 35B A3B Heretic Q4_K_M or Qwen3-Coder-Next Abliterated Q3_K_M | 36.0 or 39.8GB | Qwen4 knowledge 36.5; Qwen3-Coder-Next SWE-bench 49/100 | Qwen4 is newer and stronger for general agent work. |
| 96GB or more | Qwen3.8-Flash-Next Abliterated v2 | UD-IQ4_XS 93.7GB, UD-Q4_K_XL 111GB, Q8_0 188GB | SWE-bench Verified 100: 83/100 for UD-Q4_K_XL, 82/100 for Q8_0 | Top local coding score in truthprotectors, but Qwen Community License 1.0 and large memory requirement. |

## Large and reference models

These are top abliterated or uncensored options that do not fit Kaggle 2x T4 or a normal local GPU. They are listed for completeness and for users with large unified memory or multi-GPU servers.

| Model | Size | License | Key evidence | Best for |
| --- | --- | --- | --- | --- |
| Qwen3.8-Flash-Next Abliterated v2 (Huihui) | 68.2GB IQ2_XS, 93.7GB UD-IQ4_XS, 111GB UD-Q4_K_XL, 188GB Q8_0 | Qwen Community License 1.0 | SWE-bench Verified 100: 83/100 UD-Q4_K_XL, 82/100 Q8_0. | Large-memory local coding and agent work. |
| Kimi K2.7 Code Abliterated (Huihui) | 316GB UD-Q2_K_XL | See upstream | SWE-bench Verified 100: 81/100 with one retry of failures; 71/100 single pass. | Very large memory coding server. |
| GLM-5.3-Flash Abliterated (Huihui) | 292GB UD-Q6_K_XL | See upstream | SWE-bench Verified 100: 80/100. | Large-memory local coding. |
| DeepSeek V4.1 Flash 1017 Abliterated (mrfakename / OBLITERATUS) | 394 to 648GB | MIT per upstream | SWE-bench Verified 100: 80/100 MLX. OpenUncensored ranks DeepSeek V4.1 Flash 1214 Uncensored #1 at 60.9. | Server-class agent and reasoning. |
| MiMo-V2.6-Flash-MOPD Heretic | 187GB Q4_K_M | MIT | SWE-bench style coder harness: 66/213 valid on the 216-task test; truthprotectors reports 66/100 on its 100-bug subset. | Large server, agent reliability work. |
| Qwen3-Coder-Next Abliterated (huihui / llmfan46) | Q3_K_M 39.8GB, Q4_K_M 48.6GB, Q8_0 85GB | Apache-2.0 | SWE-bench Verified 100: 49/100 Q8_0, 47/100 Q6_K; HumanEval+ 147/164, LiveCodeBench 55.1%. | 48GB or larger local coding. |
| Kimi K3.1 Pro Uncensored, DeepSeek V4.1 Flash 1214 Uncensored, Ergo Uncensored | Hosted API | Varies | OpenUncensored API leaderboard: 60.8, 60.9, 60.4 on 23 December 2026. | Users who want the strongest uncensored models without local weights. |

## Hardware fit matrix

| GPU or backend | Recommended model | Reason |
| --- | --- | --- |
| Local GTX 1650 Ti 4GB | Qwen3.5-4B Heretic Q4_K_M | 2.5GB file, fits fully in 4GB VRAM. |
| 8GB local | Qwen3.5-9B Heretic Q4_K_M or Gemma 4 E4B Heretic Q4_K_M | Both fit at 4-bit. Pick Qwen for knowledge, Gemma for vision. |
| 12GB local | Apriel 1.6 15B Thinker decensored MPOA or Qwen3.5-9B Heretic Q8_0 | 8.8GB Q4 or 9.5GB Q8. |
| 16GB local | Gemma 4 26B A4B Heretic IQ4_XS or Q4_K_S with short context | Tight fit. Use a 24GB card for Q4_K_M. |
| 24GB local | Qwen3.8-27B Abliterated, Qwen3.6-35B-A3B Heretic, or Gemma 4 31B Heretic | Best quality, speed, and general writing respectively. |
| 32GB local | Qwen4 35B A3B Heretic Q3_K_M or Gemma 4 31B Heretic Q6_K | Qwen4 needs more memory at Q4. Gemma 31B Q6 gives higher precision. |
| 48GB local | Qwen4 35B A3B Heretic Q4_K_M or Qwen3-Coder-Next Abliterated Q3_K_M | Qwen4 for general agent use, Coder-Next for coding. |
| 96GB or more | Qwen3.8-Flash-Next Abliterated v2 UD-IQ4_XS | Best local SWE-bench score in truthprotectors. |
| Kaggle 2x T4 30GB total | Qwen3.8-27B Abliterated or Qwen3.6-35B-A3B Heretic | Dense Qwen3.8 uses tensor split for speed. Qwen3.6 MoE uses layer split and runs faster at 128K context. |
| CPU only | Qwen3.5-4B Heretic or Gemma 4 E4B Heretic with a small quant | Only small models are practical. Use Ollama CPU offload and expect low speed. |

## Kaggle 2x T4 speed notes from this repository

- Qwen3.8-27B Abliterated Q4_K_M, layer split, 196,608 context, q8_0 KV, no MTP: 13.83 tok/s decode, 244 to 271 tok/s prefill on 500 to 1,000 word prompts. Streaming is smooth: median chunk gap 145 ms and no buffering in the auth proxy.
- Qwen3.8-27B MTP draft 3 with layer split at 196,608 context spilled VRAM to CPU and fell to 3.3 to 9.7 tok/s. Do not enable MTP without checking `size_vram == size` in `/api/ps`.
- The notebook sets tensor split for dense Qwen3.8 on Kaggle, with `LLAMA_ARG_FIT=off`, `LLAMA_ARG_N_GPU_LAYERS=99`, and `LLAMA_SHARE_COMPUTE_BUFFERS=0`. It falls back to layer split if tensor startup fails.
- Qwen3.6-35B-A3B uses layer split in this catalog because MoE decode is already fast and layer split has lower communication overhead.
- Remote tunnel latency is separate from model speed. OpenTunnel adds a Cloudflare-proxied bridge leg. Streaming chunks still arrive at the model rate after first token.

## Sources

- Abliterator Qwen comparison: https://abliterator.ai/abliterated-qwen
- Abliterator Gemma comparison: https://abliterator.ai/abliterated-gemma
- Abliterated LLM comparison with UGI and NatInt: https://aiaidatanews.com/en/compare/abliterated-llms/
- CommentLLM uncensored leaderboard: https://commentllm.com/uncensored-llms
- CommentLLM Gemma 4 comparison: https://commentllm.com/blog/gemma-4-uncensored
- DreamFast Qwen3.8 build comparison as summarized by Abliterator: https://abliterator.ai/abliterated-qwen
- Spicyshark uncensored leaderboard dataset: https://huggingface.co/datasets/spicysharkco/uncensored-leaderboard
- OpenUncensored leaderboard: https://openuncensored.com/uncensored-llm-leaderboard
- truthprotectors abliterated coding benchmarks: https://github.com/truthprotectors/abliterated-llm-benchmarks
- Kaggle 2x T4 long context benchmarks: https://www.kaggle.com/datasets/shirazimatin77/long-context-llm-benchmarks-on-kaggle-2x-t4
- T4-Bench: https://t4b.sdad.pro/benchmarks.html
- Qwen3.8-27B Uncensored by orcarouter: https://huggingface.co/orcarouter/Qwen3.8-27B-Uncensored
- Qwen3.8-27B Uncensored by JonathanColetti: https://huggingface.co/JonathanColetti/Qwen3.8-27B-Uncensored
- Qwen3.6-35B-A3B Heretic: https://huggingface.co/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-GGUF
- Gemma 4 31B Heretic GGUF: https://huggingface.co/mradermacher/gemma-4-31B-it-heretic-GGUF
- Gemma 4 26B A4B Heretic GGUF: https://huggingface.co/mradermacher/gemma-4-26B-A4B-it-heretic-GGUF
- Qwen3.5-9B Heretic GGUF: https://huggingface.co/llmfan46/Qwen3.5-9B-Ultra-Uncensored-Heretic-GGUF
- Qwen3.5-4B Heretic GGUF: https://huggingface.co/FadedRedStar/Qwen3.5-4B-heretic-GGUF
- Gemma 4 E4B Heretic GGUF: https://huggingface.co/mradermacher/gemma-4-E4B-it-heretic-GGUF
- Qwen4 35B A3B Heretic GGUF: https://huggingface.co/aimeri/Qwen4-35B-A3B-heretic-GGUF
- Apriel 1.6 15B decensored MPOA: https://huggingface.co/mradermacher/Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA-GGUF
- Qwen3.8-Flash-Next Abliterated v2: https://huggingface.co/huihui-ai/Huihui-Qwen3.8-Flash-Next-abliterated-v2-GGUF
