# Rework evidence and outstanding acceptance tests

## 26 October 2026

Only the shared-core source is being replaced. Live WebUI/Discord migration is not yet complete. No cloud AI code or AI-provider keys exist in the replacement core.

### Completed checks

- Hardware inspection: P2000 5120 MiB; K2200 4096 MiB; both visible and idle at 19:08 UTC. Six physical i5-8500 cores; 119 GiB RAM available; 799 GB SSD space available.
- Official llama.cpp b11905 CUDA 12.8 assets verified by their upstream SHA256. An OpenMP dependency was extracted under the SSD, not installed into ZimaOS. Separate CUDA_VISIBLE_DEVICES probes listed only the intended P2000 or only the K2200. This proves enumeration, not successful model inference on either card.
- Existing backup.py completed at 19:21:44 UTC, restore_integrity=ok, with two WebUI users and ten chats; Discord databases are also snapshotted by that tool.
- `python -m unittest discover -s tests -v`: 22 tests passed in 4.122 s on the Windows development host with local sockets enabled. Providers were fixtures. Coverage includes all supplied turns (101-turn fixture), bounded older-history summarisation, isolated style examples, annotations excluded from future model context, separate adapter authentication, SSE framing, mode overrides, public server isolation, three-speaker event/delivery history, duplicate-event rejection, voice quiet handling and failure logging.
- Compose YAML parsed with PyYAML 6.0.3 and contains core, llama and optional Discord services. This is not Docker Compose validation; that remains pending privileged access on ZimaOS.

### Not established

- First raw-persona baseline, Qwen3-30B-A3B-Instruct-2507 Q4_K_M: five turns completed. Median decode 14.37 tokens/s; worst warm first content 0.701 s; first uncached request 9.833 s; process RSS 17.78 GiB; P2000 allocation 2017 MiB. Server startup took about 23.5 s before readiness. These exclude client speech latency and do not prove concurrent/multi-chat cache performance. Callback/correction worked, but the model invented a past personal incident for a joke and was too verbose. Quality FAILED; not deployed. Newer candidates remain in progress.
- Long-history summarisation is implemented as a bounded, measured-context path preserving the recent twelve turns. It still requires real-model accuracy/latency testing; it explicitly refuses oversized individual messages or failed summaries instead of silently dropping context.
- Automatic deep triage: only narrow explicit-depth/length rules exist so far; no classifier quality claim.
- Optional interjections use the same main model with an explicit silence option, after rule-based screening and cooldown. The mechanism is fixture-tested; real-model discretion remains unverified. Cached tiny models tested on the K2200 were not reliable enough to make participation decisions. The K2200 did perform actual inference (531 MiB for the 0.5B probe), proving more than enumeration alone.
- Ten sharper style examples were approved for testing in the chat. They are enabled in the staged core profile, explicitly marked as fictional and excluded from summaries of real conversation. The first raw-persona benchmark did not use these examples; do not compare that run as if it did. Dataset capture is disabled.
- Private profile: only read for an exact configured forwarded owner ID, and never for Discord. The new private profile file is not yet populated.
- Installer re-run, model image build, actual WebUI connection and Discord migration: not yet run live. Configuration is changed through WebUI connection settings, never SQL writes.
- Nine public VCTK speech inputs were fetched: English, Scottish and Welsh studio-read utterances, with official transcripts and CC BY 4.0 attribution. These are not noisy Discord recordings. STT/TTS generation and actual voice calls remain untested. The voice source tag reviewed is @discordjs/voice 0.19.2; source support is not a passed call test.

## Candidate sources

- Baseline: https://huggingface.co/Qwen/Qwen3-30B-A3B-Instruct-2507
- Updated candidate: https://huggingface.co/Qwen/Qwen3.6-35B-A3B
- Different family: https://huggingface.co/google/gemma-4-26B-A4B
- CPU-expert/GPU-attention flags: https://github.com/ggml-org/llama.cpp/blob/b11905/tools/server/README.md

Quantized file repos and revisions are pinned in config/candidates.json. Hashes come from the pinned repo's LFS metadata; the full downloaded file is verified before use. No quality or latency values are inferred from publisher benchmarks.
