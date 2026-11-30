# Models and measured performance

Your figures will differ: run `research bench` to measure your own machine.

Measured on 29 November 2026 on the reference machine: Ryzen 5 2600X, 16 GB RAM, Radeon RX 570 8 GB
(Mesa RADV), llama.cpp b12844 Vulkan, 16k context, q8_0 KV cache, 6 threads.

## Speed (`research bench`, one run each, about 1500 prompt tokens)

| Profile | Model | Load | Prompt tok/s | Output tok/s | Memory taken* |
|---|---|---|---|---|---|
| `day` | Qwen3.5-9B Q4_K_M (5.7 GB) | 4 s | 192 | 26.8 | 6.6 GB |
| `deep` | Gemma 4 26B A4B UD-IQ4_XS (13.6 GB) | 38 s | 64 | 10.7 | 8.8 GB |
| `deep-alt` | Qwen3.6-35B-A3B UD-Q3_K_S (15.4 GB) | not measured | | | |

\* Drop in available RAM plus used VRAM. It understates the large model, whose weights are
memory-mapped and counted as reclaimable cache. About 2 GB went to swap during the `deep`
runs, which is why `min_free_gb` stays at 16.

### GPU offload, `deep` profile

| Extra flags | Prompt tok/s | Output tok/s |
|---|---|---|
| none (llama.cpp auto-fit) | 64 | 10.7 |
| `--n-gpu-layers 99 --n-cpu-moe 30` | 49 | 7.3 |
| `--n-gpu-layers 99 --n-cpu-moe 22` | 67 | 10.5 |
| `--n-gpu-layers 99 --n-cpu-moe 18` | 68 | 11.3 |

Auto-fit is kept: the hand-tuned gain is under 10%, and a fixed setting can fail when the
desktop is already using more VRAM.

## Whole jobs (`quick` budget, 4 pages)

| Profile | Question | Model and network time |
|---|---|---|
| `day` | SQLite WAL (run interrupted and resumed) | about 3 min |
| `day` | HTTP/3, run by the background service | about 3 min |
| `deep` | HTTP/3 | about 9 min |

`standard` reads up to 30 pages and `thorough` up to 80. Scaling from these runs suggests
well under an hour on `day` and one to two hours on `deep` for `standard`, but neither
budget has been timed.

## Claim checking (`research eval-judge`, 12 hand-written claims, one run)

| Profile | False claims caught | True claims accepted |
|---|---|---|
| `day` | 8/8 | 2/4 |
| `deep` | 8/8 | 4/4 |

The false claims are fairly obvious ones, and the sample is tiny. It does not show how often
subtle overstatements slip through. In the first real `day` job all 18 claims passed, though
a few read as slightly stronger than their quotes.

## Verified against this build

- `response_format` with a JSON schema constrains replies on `/v1/chat/completions`.
- `chat_template_kwargs: {"enable_thinking": false}` turned thinking off for Qwen3.5.
- The Polaris workaround `GGML_VK_ALLOW_GRAPHICS_QUEUE=1` was not needed.

## Changing models

Add the file to `config/models.toml` (see the README) with its revision, size and SHA-256 (all shown on the
Hugging Face file page), point a profile at it in `config/research.toml`, then run `bench`, `eval-judge` and
`eval-queue`. Turning on `thinking` for a profile may improve judgement but costs many more
tokens, and has not been tested here.
