# Rework evidence and outstanding acceptance

## Live deployment, 27 October 2026

The user ran `sudo sh /media/SSD-SanDisk/GrevMind/code/rework/install.sh --apply --connect-web --discord` from source snapshot eb960bfe4a0fab5c9a3ac2f29edc7e63b5058be1. The installer reported the shared-core Discord gateway connected and stopped the previous GrevMind CPU main, router, agent and Ollama containers. Saved models, databases and rollback sources remain. No Discord test message was sent by the installer.

Read-only SSH verification:

```text
curl -fsS http://127.0.0.1:18884/health
{"status": "ok", "generation_checked": false}

Authenticated GET /v1/models
sole model: grevmind

RO routing ledger, installer WebUI generation verification
source=web model=gemma4-26b mode=fast status=complete latency=13.579s

nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu --format=csv,noheader
Quadro P2000, 3503 MiB, 5120 MiB, 0 %
Quadro K2200, 5 MiB, 4096 MiB, 0 %

free -g
Mem: total=125 used=7 free=38 buff/cache=81 available=118

curl -fsS http://127.0.0.1:2283/api/server/ping
{"res":"pong"}
```

The health endpoint alone does not generate. The WebUI installer verification did generate through the authenticated API. An actual ten-turn browser session is pending sign-in. Immich's ping proves only that endpoint, not every existing app workflow. SSH still cannot sudo without the user's password; no security bypass was added.

A curated private profile contains only application-confirmed name, owner-approved style/local-inference/voice preferences and storage location. It is mounted read-only into the core and injected only for the exact authenticated WebUI owner ID. Discord receives no private profile. No age or other private facts were inferred from old test conversations.

## Conversation comparisons

All weights were downloaded at pinned revisions and checked against upstream hashes. Measurements used official llama.cpp b11905 CUDA 12.8, CPU MoE experts, P2000 attention/KV, context 8192, one slot, six threads. K2200 was excluded from these model processes.

| Candidate | Median tokens/s | Warm first content | Cold first content | P2000 | Maximum RSS | Result |
|---|---:|---:|---:|---:|---:|---|
| Qwen3-30B-A3B Instruct 2507 Q4_K_M | 14.37 | worst 0.701 s | 9.833 s | 2017 MiB | 17.78 GiB | Invented anecdote; verbose; not selected |
| Qwen3.6-35B-A3B UD-Q4_K_M | 16.17 | worst 0.655 s | 11.491 s | 2671 MiB | see raw report | Repetition and invented repair detail; not selected |
| Gemma 4 26B-A4B UD-Q4_K_M | 12.823 | 3.245–3.395 s | 9.766 s | 3501 MiB | 17.663 GiB | Selected for conversation, now live |

With approved style examples through the real core, Gemma's ten synthetic turns completed with warm first content 2.408–3.533 s and cold first content 13.585 s. It retained the drip correction, recalled the dropped spanner and declined to invent unknown personal facts. The user accepted approximately 3.3 s warm starts. Full synthetic transcripts and JSON reports were delivered in this chat. Replay is not browser acceptance. Mixed web/Discord prefixes, multiple users and concurrent requests can lose prompt caching; those timings are not established.

The same model handles fast/deep modes. Narrow explicit-depth/length rules and /fast, /deep overrides are used; unreliable tiny participation classifiers were not deployed. Optional public interjections use the main model and a silence option. Real group discretion still needs observation.

## Coding is not accepted yet

Gemma deep mode completed the synthetic topology task in 182.517 s, with first final-answer content at 102.427 s and 1944 total generated tokens. Its six embedded tests passed. An independent single-use-iterator test failed because dependencies were consumed twice. A later repair request through the deployed core took 33.779 s and still failed that case: `{'a': iter(['b'])}` returned `['a', 'b']` instead of `['b', 'a']`. Eight other independent checks passed. This is a recorded failure, not correct-and-complete coding acceptance.

Qwen3.6 initially exhausted all 4096 tokens in reasoning after 303.725 s with no final answer. A 1024-token reasoning budget produced a complete answer in 158.405 s, but its independent iterator test also failed. Gemma uses the same bounded-thinking mechanism; no tiny coding specialist remains in the new architecture.

## Speech and software checks

See [speech measurements](speech-measurements.md) for actual British studio speech, Lewis, F5 and component HTTP results. Voice source/build readiness does not establish audible Discord calls or encryption operation.

- Python fixture suite: `python -m unittest discover -s tests -q`, 34 passed in 4.674 s. Coverage includes history, owner/adapter isolation, public decisions, incomplete streams, delivery history and supported WebUI API rollback. Providers are fixtures.
- Node: `node --test voice/test_pipeline.mjs`, six offline tests passed in 88.452 ms. Early sentence delivery, interruption, SSE framing and incomplete-stream handling are covered.
- The first live installer validated Compose and built the chat/model/text images. New voice image builds remain pending privileged execution. Local YAML parsing is not Docker validation of the new speech profile.
- Backup integrity was checked by the installer before migration. No direct WebUI SQL writes. Docker-managed image layers/logs stay on the existing NVMe Docker root; application data/assets remain on SanDisk.

## Outstanding live acceptance

Actual ten-turn WebUI browser conversation; correct complete deep coding answer; three-person Discord text conversation; invite/receive/decrypt/speak in a real Discord voice call; interruption and quiet behaviour; two-person unrelated conversation remaining silent; same-style cross-surface answers; full installer rerun preserving service IDs; unrelated app workflows and sustained idle CPU check. None is marked passed from unit tests or synthetic speakers.

## Primary sources used

- https://huggingface.co/Qwen/Qwen3-30B-A3B-Instruct-2507
- https://huggingface.co/Qwen/Qwen3.6-35B-A3B
- https://huggingface.co/google/gemma-4-26B-A4B
- https://github.com/ggml-org/llama.cpp/blob/b11905/tools/server/README.md

Pinned quantized revisions and selection evidence are in config/candidates.json and config/selection.json.
