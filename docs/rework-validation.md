# Rework evidence and outstanding acceptance tests

## 26 October 2026

Only the shared-core source is being replaced. Live WebUI/Discord migration is not yet complete. No cloud AI code or AI-provider keys exist in the replacement core.

### Completed checks

- Hardware inspection: P2000 5120 MiB; K2200 4096 MiB; both visible and idle at 19:08 UTC. Six physical i5-8500 cores; 119 GiB RAM available; 799 GB SSD space available.
- Official llama.cpp b11905 CUDA 12.8 assets verified by their upstream SHA256. An OpenMP dependency was extracted under the SSD, not installed into ZimaOS. Separate CUDA_VISIBLE_DEVICES probes listed only the intended P2000 or only the K2200. This proves enumeration, not successful model inference on either card.
- Existing backup.py completed at 19:21:44 UTC, restore_integrity=ok, with two WebUI users and ten chats; Discord databases are also snapshotted by that tool.
- `python -m unittest discover -s tests -v`: 13 tests passed in 2.329 s on the Windows development host with local sockets enabled. Providers were fixtures. Coverage includes all supplied turns (101-turn fixture), bounded older-history summarisation, annotations excluded from future model context, separate adapter authentication, SSE final/DONE framing, mode overrides, public server isolation, failure logging, and stop/follow-up behaviour.
- Compose YAML parsed with PyYAML 6.0.3 and contains core, llama and optional Discord services. This is not Docker Compose validation; that remains pending privileged access on ZimaOS.

### Not established

- Conversation quality, 8 tokens/s and warm first-content <2 s: benchmark in progress. No candidate is selected.
- Long-history summarisation is implemented as a bounded, measured-context path preserving the recent twelve turns. It still requires real-model accuracy/latency testing; it explicitly refuses oversized individual messages or failed summaries instead of silently dropping context.
- Automatic deep triage: only narrow explicit-depth/length rules exist so far; no classifier quality claim.
- Optional unsolicited useful interjections: disabled pending a measured usefulness gate. Addressed messages, replies and follow-ups remain supported.
- Style examples: no examples approved or injected. Dataset capture is disabled.
- Private profile: only read for an exact configured forwarded owner ID, and never for Discord. The new private profile file is not yet populated.
- Installer re-run, model image build, actual WebUI connection and Discord migration: not yet run live. Configuration is changed through WebUI connection settings, never SQL writes.
- Discord voice receive/DAVE, speech benchmarks, barge-in, real British-speech accuracy and end-to-end audio latency: not yet run. The voice source tag reviewed is @discordjs/voice 0.19.2; source support is not a passed call test.

## Candidate sources

- Baseline: https://huggingface.co/Qwen/Qwen3-30B-A3B-Instruct-2507
- Updated candidate: https://huggingface.co/Qwen/Qwen3.6-35B-A3B
- Different family: https://huggingface.co/google/gemma-4-26B-A4B
- CPU-expert/GPU-attention flags: https://github.com/ggml-org/llama.cpp/blob/b11905/tools/server/README.md

Quantized file repos and revisions are pinned in config/candidates.json. Hashes come from the pinned repo's LFS metadata; the full downloaded file is verified before use. No quality or latency values are inferred from publisher benchmarks.
