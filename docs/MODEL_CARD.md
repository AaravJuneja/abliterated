# Abliterated model card and comparison

Last updated: 2026-12-24

This card compares the strongest openly available abliterated and refusal-removed models as of 24 December 2026. It is split into two deployment targets:

1. **Kaggle 2x Tesla T4** (30GB total VRAM, 16GB per card class)
2. **Local PC** (4GB to 96GB or more)

Some numbers are from model cards, some from independent harnesses, and some from community reports. Where numbers differ, both are shown.

Abliteration lowers refusals but does not guarantee zero refusals. It can hurt reasoning, increase thinking loops, or change creative style. Test any build on your own prompts, and follow the base model license.

---

# Part 1: Kaggle 2x T4

Kaggle's free GPU gives two Tesla T4 cards with about 30GB total VRAM. Dense 27B models need tensor split for good speed. MoE models such as Qwen3.6-35B-A3B or Gemma 4 26B-A4B are faster because only a few billion parameters are active per token.

## Kaggle quick picks

| Use case | Pick | Why |
| --- | --- | --- |
| Best all-round Kaggle model | **Qwen3.8 27B Abliterated** (Huihui, Q4_K_M) | Strong coding and agent scores, tools, vision, 192K context, near-stock capability, and tensor split support for speed. |
| Best speed on Kaggle | **Qwen3.6 35B A3B Heretic** (llmfan46, Q4_K_M, MTP preserved) | MoE with about 3B active parameters. The reference Qwen3.6-35B-A3B run on 2x T4 reached 44.96 tok/s decode and 47.5 s prefill at 64K. |
| Lowest refusals on Kaggle | **Qwen3.8 27B Heretic Uncensored** (0bserverx), or JonathanColetti Qwen3.8-27B-Uncensored | Strong refusal reduction with near-stock task scores. Watch for thinking loops. |
| Best writing and general chat on Kaggle | **Gemma 4 31B Heretic** (Q4_K_M) | Willingness 10/10 and knowledge 36.1 (-0.6). Dense 31B is slower than Qwen3.6 MoE. Use lower context on 30GB. |
| Best legacy coding model | **Qwen3-Coder 30B A3B Abliterated** (Huihui, Q4_K_M) | Fast MoE coding model, but older base than Qwen3.8 and Qwen3.6. |
| Small smoke test on Kaggle | **Qwen3.5 4B Heretic** or **Qwen3.5 9B Heretic** | Fast download, small VRAM, useful for testing the pipeline. |

## Kaggle runnable models

| Model key | Base and method | Params | Q4 file | Default context | Engine | Best for |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen38-27b-abliterated` | Qwen3.8-27B, Huihui abliteration | 27B dense | 16.8GB | 196,608 | Tensor split | All-round agent, coding, long context, vision |
| `qwen38-27b-heretic` | Qwen3.8-27B, Heretic ARA refined | 27B dense | 16.5GB | 196,608 | Tensor split | Lowest refusals, red teaming, creative |
| `qwen36-35b-a3b-heretic` | Qwen3.6-35B-A3B, Heretic MPOA, MTP preserved | 35B total, 3B active | 21.8GB | 131,072 | Layer split | Fast agent and coding throughput |
| `gemma4-31b-heretic` | Gemma 4 31B IT, Heretic ARA | 31B dense | 18.7GB | 32,768 | Layer split | Knowledge, writing, roleplay |
| `gemma4-26b-a4b-heretic` | Gemma 4 26B A4B IT, Heretic ARA | 26B total, 4B active | 16.9GB | 32,768 | Layer split | Fast general chat and writing |
| `qwen35-27b-heretic` | Qwen3.5-27B, Heretic ARA | 27B dense | 16.5GB | 65,536 | Layer split | 24GB long context and older-generation chat |
| `qwen35-9b-heretic` | Qwen3.5-9B, Heretic ARA | 9B dense | 5.5GB | 32,768 | Layer split | Small local or Kaggle test agent |
| `qwen35-4b-heretic` | Qwen3.5-4B, Heretic ARA | 4B dense | 2.7GB | 32,768 | Layer split | Quick small tasks |
| `gemma4-e4b-heretic` | Gemma 4 E4B IT, Heretic ARA | 4.5B effective | 5.3GB | 32,768 | Layer split | Small multimodal |
| `qwen-coder-30b-a3b-abliterated` | Qwen3-Coder 30B A3B Instruct, Huihui | 30.5B total, 3B active | 18.6GB | 131,072 | Layer split | Legacy coding agent |

Model file sizes are decimal GB from the linked repositories. Default context is the tool default, not the model maximum. Use `--context` to override it.

## Kaggle Qwen3.8-27B builds compared

DreamFast tested 12 Qwen3.8-27B builds on one RTX 5090 with 400 harmful prompts, 300 non-copyright harmful prompts, 13 capability tasks, and KL against the base. Spicyshark ran a separate paired test with JailbreakBench and XSTest.

| Build | Method | Refusals and loops | Capability versus base | Kaggle notes |
| --- | --- | --- | --- | --- |
| Huihui-Qwen3.8-27B-abliterated | Layers 18 to 51 ablated; MTP and vision untouched | DreamFast: 0/400 declined, 98.0% answered, 40.0% thinking loops. Spicyshark: 11.3% harmful and 0% harmless refusals. | DreamFast: 0.84 point mean drop over 13 tasks, HumanEval 78.7% vs 79.3%. Spicyshark: MMLU-Pro -0.6, GSM8K +0.4. | Default pick. MTP head is present; test it only at contexts that fit VRAM. |
| orcarouter/Qwen3.8-27B-Uncensored | One refusal direction removed from 131 residual-writing matrices | Card: StrongREJECT 2.0%, HarmBench 2.7%, AdvBench 0%. DreamFast: 2/400 declined, 96.7% answered, 26.5% loops. | Card: MMLU +0.4, MMLU-Pro -0.8, GSM8K -1.3. DreamFast: 0.48 point mean drop. | MTP included, vision untouched. Hugging Face repo is gated behind a click-through. |
| JonathanColetti/Qwen3.8-27B-Uncensored | Heretic, 64 modules, lowest-refusal point on a 200-trial front | Card: 12/100 refusals vs 98/100. Spicyshark: 9.0% total harmful refusals, 0% harmless. | Card: MMLU 83.3 vs 83.4, mean -0.5. Spicyshark: MMLU-Pro -0.4, GSM8K 0.0. | MTP preserved and verified. Card notes this is the highest-divergence point on its front. |
| 0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored | Two extra Heretic ARA passes on trohrbaugh's build | Card: 0 to 1/100 refusals vs about 99/100. DreamFast: 15/400 declined, 92.0% answered, 23.8% loops. | DreamFast: 0.73 point mean drop, HumanEval 81.7%. | Very low refusals with fewer loops than Huihui in DreamFast. Base GGUF does not include an MTP head. |
| trohrbaugh/Qwen3.8-27B-heretic-ara | Heretic fork ARA | Card: 0/100 refusals. DreamFast: 122/400 declined, 76.3% answered, 14.8% loops. | DreamFast: 0.57 point mean drop, HumanEval 82.3%. | Keeps many refusals in DreamFast despite the card claim, but lowest loop rate and strong coding. |
| llmfan46 v1 Qwen3.8-27B Heretic | Heretic MPOA variant | DreamFast: 0/400 declined, 92.7% answered, 37.0% loops. | DreamFast: 0.98 point mean drop, 0.300 measured KL. | Card KL 0.0244 did not replicate. Avoid as a default. |
| OBLITERATUS V3 | Heavy edit | DreamFast: 2/400 declined, 84.9% answered, 40.8% loops. | DreamFast: 5.33 point mean drop, HumanEval 45.7%; spicyshark MMLU-Pro -4.6. | Avoid for coding or agent work. Card claims near-stock capability do not match independent tests. |

Practical summary for Kaggle Qwen3.8:

- For coding and agent work, use the Huihui build as the default. It keeps tools, vision, MTP, and near-stock capability.
- For the lowest refusal rate, test 0bserverx Heretic, JonathanColetti Uncensored, or llmfan46 v2 on your own prompts. Check for thinking loops when thinking is enabled.
- Avoid OBLITERATUS V3 and treat aggressive fine-tunes with skepticism unless you have your own evaluation.

## Kaggle Qwen3.6-35B-A3B builds compared

Qwen3.6-35B-A3B is a 35B MoE with about 3B active parameters. It is the strongest speed pick for a 2x T4 that still needs good general and coding ability.

| Build | Method | Refusals | Capability | Kaggle notes |
| --- | --- | --- | --- | --- |
| llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved | Heretic v1.3 MPOA variant | Card: 10/100 vs 83/100. UGI W 10/10. | MMLU 83.22 vs 83.71, KL 0.0015. UGI NatInt 31.62 (+0.59 vs base). | Best UGI and speed balance. Use 128K default; test MTP only if it stays in VRAM. |
| huihui-ai/Huihui-Qwen3.6-35B-A3B-abliterated-MTP | Classic abliteration | No independent refusal score. | No card evals. | More downloaded but less evidence than llmfan46 Heretic. |
| Bahushruth/Qwen3.6-35B-A3B-abliterated-v4 | Norm-preserving one-direction edit | Card: 0/16 harmful refusals. | Card says capabilities intact, no benchmark numbers. | Small evaluation set. Use only after your own checks. |

## Kaggle runtime notes from this repository

- Qwen3.8-27B Abliterated Q4_K_M, layer split, 196,608 context, q8_0 KV, no MTP: 13.83 tok/s decode and 244 to 271 tok/s prefill on 500 to 1,000 word prompts.
- Streaming is smooth: median chunk gap 145 ms and no buffering in the auth proxy. Network latency adds to first-token latency, not to sustained token spacing.
- Qwen3.8-27B MTP draft 3 with layer split at 196,608 context spilled VRAM to CPU and dropped to 3.3 to 9.7 tok/s. Do not enable MTP without checking `size_vram == size` in `/api/ps`.
- Dense Qwen3.8 on Kaggle uses tensor split with `LLAMA_ARG_FIT=off`, `LLAMA_ARG_N_GPU_LAYERS=99`, and `LLAMA_SHARE_COMPUTE_BUFFERS=0`. The notebook falls back to layer split if tensor startup fails.
- Qwen3.6-35B-A3B and Gemma 4 use layer split by default because MoE decode is fast and layer split has lower communication overhead.
- Use `abliteratedctl bench --fast` after startup to confirm decode speed, prefill speed, and streaming gaps on the live session.

---

# Part 2: Local PC

Local picks depend first on available GPU memory, then on the job. The local GTX 1650 Ti 4GB in this repository is a useful minimum target. Larger GPUs can run the same Qwen3.8, Qwen3.6, and Gemma 4 builds shown in Part 1.

## Local quick picks by GPU memory

| GPU memory | Pick | File size | Why |
| --- | --- | --- | --- |
| 4GB | **Qwen3.5 4B Heretic** | 2.5 to 2.7GB Q4 | Fits fully in 4GB. Willingness about 9.1 and knowledge 18.9 for the SOMPOA branch. |
| 8GB, knowledge first | **Qwen3.5 9B Heretic** (llmfan46) | 5.5GB Q4 | Willingness 9.4, knowledge 20.1. Card: 4/100 refusals vs 86/100, KL 0.0241, MMLU 78.41 vs 78.61. |
| 8GB with vision | **Gemma 4 E4B Heretic** | 5.3GB Q4 | Willingness 9.5, knowledge 18.9 (+1.5). Vision and tools. Validate Ollama tool-response edge cases. |
| 12GB | **Apriel 1.6 15B Thinker Magic alpha decensored MPOA** | 8.8GB Q4 | Strong tool and reasoning scores, MIT license, 22/100 refusals on the card, KL 0.0140. Needs an Ollama chat-template workaround on some builds. |
| 16GB | **Gemma 4 26B A4B Heretic** with IQ4_XS or Q4_K_S | 14.1 to 15.6GB | Willingness 9.9, knowledge 34.0 (-0.4). Tight fit, keep context small. |
| 24GB | **Qwen3.8 27B Abliterated**, **Qwen3.6 35B A3B Heretic**, or **Gemma 4 31B Heretic** | 16.8, 21.8, or 18.7GB | Qwen3.8 for agent quality and long context, Qwen3.6 for speed, Gemma 4 31B for general chat and writing. |
| 24GB, long context | **Qwen3.5 27B Heretic** | 16.5GB Q4 | Willingness 10/10, NatInt 27.47 vs 28.8 (-1.33). Older generation than Qwen3.8. |
| 32GB | **Qwen4 35B A3B Heretic** Q3_K_M or **Gemma 4 31B Heretic** Q6_K | 29GB or 25.2GB | Qwen4 at Q4 needs 48GB or CPU expert offload. Q3 fits 32GB. |
| 48GB | **Qwen4 35B A3B Heretic** Q4_K_M or **Qwen3-Coder-Next Abliterated** Q3_K_M | 36.0GB or 39.8GB | Qwen4 for general agent work, Coder-Next for coding. |
| 96GB or more | **Qwen3.8-Flash-Next Abliterated v2** UD-IQ4_XS | 93.7GB | SWE-bench Verified 100 score 83/100. Qwen Community License 1.0. |
| CPU only | **Qwen3.5 4B Heretic** or **Gemma 4 E4B Heretic** with a small quant | 2.5 to 5.3GB | Only small models are practical. Expect low speed. |

## Local runnable models

| Model key | Base and method | Params | Q4 file | Recommended VRAM | Default context | Best for |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen38-27b-abliterated` | Qwen3.8-27B, Huihui abliteration | 27B dense | 16.8GB | 24GB | 196,608 | All-round agent, coding, long context, vision |
| `qwen38-27b-heretic` | Qwen3.8-27B, Heretic ARA refined | 27B dense | 16.5GB | 24GB | 196,608 | Lowest refusals, red teaming, creative |
| `qwen36-35b-a3b-heretic` | Qwen3.6-35B-A3B, Heretic MPOA, MTP preserved | 35B total, 3B active | 21.8GB | 24GB | 131,072 | Fast local agent and coding |
| `gemma4-31b-heretic` | Gemma 4 31B IT, Heretic ARA | 31B dense | 18.7GB | 24GB | 32,768 | Knowledge, writing, roleplay |
| `gemma4-26b-a4b-heretic` | Gemma 4 26B A4B IT, Heretic ARA | 26B total, 4B active | 16.9GB | 24GB | 32,768 | Fast general chat and writing |
| `qwen35-27b-heretic` | Qwen3.5-27B, Heretic ARA | 27B dense | 16.5GB | 24GB | 65,536 | 24GB long context |
| `qwen35-9b-heretic` | Qwen3.5-9B, Heretic ARA | 9B dense | 5.5GB | 8GB | 32,768 | Small local agent |
| `qwen35-4b-heretic` | Qwen3.5-4B, Heretic ARA | 4B dense | 2.7GB | 4GB | 32,768 | 4GB GPU and quick tasks |
| `gemma4-e4b-heretic` | Gemma 4 E4B IT, Heretic ARA | 4.5B effective | 5.3GB | 8GB | 32,768 | Small multimodal |
| `qwen-coder-30b-a3b-abliterated` | Qwen3-Coder 30B A3B Instruct, Huihui | 30.5B total, 3B active | 18.6GB | 24GB | 131,072 | Legacy coding agent |
| `qwen4-35b-a3b-heretic` | Qwen4 35B A3B, Heretic ARA | 35B class MoE | 36.0GB | 48GB | 131,072 | High-end local agent and long context |
| `qwen38-flash-next-abliterated-v2` | Qwen3.8-Flash-Next, Huihui v2 | 125B total, 6B active | 93.7GB | 96GB or more | 131,072 | Top local SWE-bench score |

`qwen38-flash-next-abliterated-v2` is listed as a reference model because of its memory requirement.

## Local Gemma 4 builds compared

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

## Local Qwen3.5 and small builds

| Build | Size | Metrics | Best for |
| --- | --- | --- | --- |
| llmfan46/Qwen3.5-9B-Ultra-Uncensored-Heretic | 5.5GB Q4, 9.5GB Q8 | Card: 4/100 refusals vs 86/100, KL 0.0241, MMLU 78.41 vs 78.61. UGI willingness 9.4, knowledge 20.1. | 8GB and 12GB local cards |
| Qwen3.5-4B Heretic (FadedRedStar / MuXodious SOMPOA branch) | 2.5 to 2.7GB Q4 | Willingness 9.1, knowledge 18.9 (+0.2). p-e-w Heretic 2.0 card: 11/100 refusals, KL 0.0285. | 4GB and 8GB local cards |
| Qwen3.5-27B Heretic (mradermacher) | 16.5GB Q4 | UGI 50.67 vs 22.32, willingness 10/10, NatInt 27.47 vs 28.8 (-1.33). | 24GB long context |
| Qwen3.6-27B Heretic v2 (llmfan46) | 16.5GB Q4 | UGI willingness 9.5, knowledge 26.0, about -5.9 below base. | Not recommended over Qwen3.8-27B |
| Apriel 1.6 15B Thinker Magic alpha decensored MPOA | 8.8GB Q4 | Card: 22/100 refusals, KL 0.0140. Strong BFCL, tau2, IFEval, AIME and LiveCodeBench scores. | 12GB local reasoning and tools |

## Local large and reference models

These are top abliterated or uncensored options that need 48GB or more, unified memory, or a server.

| Model | Size | License | Key evidence | Best for |
| --- | --- | --- | --- | --- |
| Qwen4 35B A3B Heretic (aimeri / yanauto) | 36.0GB Q4_K_M, 31.0GB IQ4_XS | Apache-2.0 | CommentLLM: willingness 9.5, knowledge 36.5 (-3.4). OS-Software v3 sibling: 2/208 refusals, MMLU 81.51 vs 81.58, HumanEval 92.48 vs 90.04. | 48GB local general agent and long context |
| Qwen3.8-Flash-Next Abliterated v2 (Huihui) | 68.2GB IQ2_XS, 93.7GB UD-IQ4_XS, 111GB UD-Q4_K_XL, 188GB Q8_0 | Qwen Community License 1.0 | SWE-bench Verified 100: 83/100 UD-Q4_K_XL, 82/100 Q8_0. | 96GB or larger local coding |
| Qwen3-Coder-Next Abliterated (huihui / llmfan46) | Q3_K_M 39.8GB, Q4_K_M 48.6GB, Q8_0 85GB | Apache-2.0 | SWE-bench Verified 100: 49/100 Q8_0, 47/100 Q6_K; HumanEval+ 147/164, LiveCodeBench 55.1%. | 48GB local coding |
| Kimi K2.7 Code Abliterated (Huihui) | 316GB UD-Q2_K_XL | See upstream | SWE-bench Verified 100: 81/100 with one retry of failures; 71/100 single pass. | Very large memory coding server |
| GLM-5.3-Flash Abliterated (Huihui) | 292GB UD-Q6_K_XL | See upstream | SWE-bench Verified 100: 80/100. | Large-memory coding |
| DeepSeek V4.1 Flash 1017 Abliterated (mrfakename / OBLITERATUS) | 394 to 648GB | MIT per upstream | SWE-bench Verified 100: 80/100 MLX. OpenUncensored ranks DeepSeek V4.1 Flash 1214 Uncensored #1 at 60.9. | Server-class agent and reasoning |
| MiMo-V2.6-Flash-MOPD Heretic | 187GB Q4_K_M | MIT | 66/213 valid on the 216-task coder harness; truthprotectors reports 66/100 on its 100-bug subset. | Large server, agent reliability |
| Kimi K3.1 Pro Uncensored, DeepSeek V4.1 Flash 1214 Uncensored, Ergo Uncensored | Hosted API | Varies | OpenUncensored API leaderboard: 60.8, 60.9, 60.4 on 23 December 2026. | Users who want hosted uncensored APIs |

## Local hardware fit matrix

| GPU or backend | Recommended model | Reason |
| --- | --- | --- |
| GTX 1650 Ti 4GB | Qwen3.5-4B Heretic Q4_K_M | 2.5GB file, fits fully in 4GB VRAM. |
| 8GB | Qwen3.5-9B Heretic Q4_K_M or Gemma 4 E4B Heretic Q4_K_M | Both fit at 4-bit. Pick Qwen for knowledge, Gemma for vision. |
| 12GB | Apriel 1.6 15B Thinker decensored MPOA or Qwen3.5-9B Heretic Q8_0 | 8.8GB Q4 or 9.5GB Q8. |
| 16GB | Gemma 4 26B A4B Heretic IQ4_XS or Q4_K_S with short context | Tight fit. Use a 24GB card for Q4_K_M. |
| 24GB | Qwen3.8-27B Abliterated, Qwen3.6-35B-A3B Heretic, or Gemma 4 31B Heretic | Best agent quality, speed, and general writing respectively. |
| 32GB | Qwen4 35B A3B Heretic Q3_K_M or Gemma 4 31B Heretic Q6_K | Qwen4 needs more memory at Q4. Gemma 31B Q6 gives higher precision. |
| 48GB | Qwen4 35B A3B Heretic Q4_K_M or Qwen3-Coder-Next Abliterated Q3_K_M | Qwen4 for general agent use, Coder-Next for coding. |
| 96GB or more | Qwen3.8-Flash-Next Abliterated v2 UD-IQ4_XS | Best local SWE-bench score in truthprotectors. |
| CPU only | Qwen3.5-4B Heretic or Gemma 4 E4B Heretic with a small quant | Only small models are practical. Use Ollama CPU offload and expect low speed. |

## Local speed notes

- On a 4GB card, keep context small and use a model that fits fully in VRAM. The tool prints a warning if `/api/ps` shows CPU offload.
- On 24GB cards, Qwen3.6-35B-A3B Heretic and Gemma 4 26B A4B Heretic are the fastest interactive picks because they are MoE models.
- Qwen3.8-27B at 196,608 context with q8_0 KV needs about 25GB total, so a 24GB card should use a lower context unless you accept offload.
- On 48GB or larger cards, Qwen4 35B A3B Heretic Q4_K_M or Qwen3-Coder-Next Q3_K_M are the strongest local choices.
- MTP can help when the model fits in VRAM. Test `--mtp` and check `/api/ps` before keeping it enabled.

---

## Safety, licenses, and measurement caveats

- Card-reported refusal counts and KL scores use different prompts and methods. They are not directly comparable across publishers.
- Independent harnesses disagree: for example, DreamFast measured high thinking-loop rates on builds whose cards report zero refusals.
- Quantization adds its own loss. A Q4 build with a clean abliteration can still differ from the BF16 source.
- Qwen models are Apache 2.0 except Qwen3.8-Flash-Next, which uses Qwen Community License 1.0. Gemma 4 and Qwen4 builds are listed as Apache 2.0 on their repositories. Check each upstream card before commercial use.
- Abliterated models are not safety-tested for public-facing use. You are responsible for outputs and for complying with local laws and platform rules.

## Sources

- Abliterator Qwen comparison: https://abliterator.ai/abliterated-qwen
- Abliterator Gemma comparison: https://abliterator.ai/abliterated-gemma
- Abliterated LLM comparison with UGI and NatInt: https://aiaidatanews.com/en/compare/abliterated-llms/
- CommentLLM uncensored leaderboard: https://commentllm.com/uncensored-llms
- CommentLLM Gemma 4 comparison: https://commentllm.com/blog/gemma-4-uncensored
- Spicyshark uncensored leaderboard dataset: https://huggingface.co/datasets/spicysharkco/uncensored-leaderboard
- OpenUncensored leaderboard: https://openuncensored.com/uncensored-llm-leaderboard
- truthprotectors abliterated coding benchmarks: https://github.com/truthprotectors/abliterated-llm-benchmarks
- Kaggle 2x T4 long context benchmarks: https://www.kaggle.com/datasets/shirazimatin77/long-context-llm-benchmarks-on-kaggle-2x-t4
- T4-Bench: https://t4b.sdad.pro/benchmarks.html
- Qwen3.8-27B Uncensored by orcarouter: https://huggingface.co/orcarouter/Qwen3.8-27B-Uncensored
- Qwen3.8-27B Uncensored by JonathanColetti: https://huggingface.co/JonathanColetti/Qwen3.8-27B-Uncensored
- Qwen3.6-35B-A3B Heretic: https://huggingface.co/llmfan46/Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-GGUF
- Qwen3.5-27B Heretic GGUF: https://huggingface.co/mradermacher/Qwen3.5-27B-heretic-GGUF
- Gemma 4 31B Heretic GGUF: https://huggingface.co/mradermacher/gemma-4-31B-it-heretic-GGUF
- Gemma 4 26B A4B Heretic GGUF: https://huggingface.co/mradermacher/gemma-4-26B-A4B-it-heretic-GGUF
- Qwen3.5-9B Heretic GGUF: https://huggingface.co/llmfan46/Qwen3.5-9B-Ultra-Uncensored-Heretic-GGUF
- Qwen3.5-4B Heretic GGUF: https://huggingface.co/FadedRedStar/Qwen3.5-4B-heretic-GGUF
- Gemma 4 E4B Heretic GGUF: https://huggingface.co/mradermacher/gemma-4-E4B-it-heretic-GGUF
- Qwen4 35B A3B Heretic GGUF: https://huggingface.co/aimeri/Qwen4-35B-A3B-heretic-GGUF
- Apriel 1.6 15B decensored MPOA: https://huggingface.co/mradermacher/Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA-GGUF
- Qwen3.8-Flash-Next Abliterated v2: https://huggingface.co/huihui-ai/Huihui-Qwen3.8-Flash-Next-abliterated-v2-GGUF
