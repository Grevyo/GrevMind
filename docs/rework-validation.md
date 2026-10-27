# Rework evidence and outstanding acceptance tests

## 27 October 2026

- Gemma 4 26B-A4B UD-Q4_K_M completed the same five-turn comparison: median 12.823 generated tokens/s; warm first content 3.245–3.395 s; uncached first content 9.766 s; P2000 3501 MiB; maximum process RSS 17.663 GiB. The user explicitly accepted approximately 3.3 s warm latency.
- With the approved examples through the real core, all ten synthetic turns completed. Warm first content 2.408–3.533 s; uncached first content 13.585 s. It correctly retained the drip correction, recalled the dropped spanner and declined to invent unknown personal facts. Full transcripts are saved privately for review. This is not a live WebUI session.
- Gemma deep mode completed in 182.517 s, first final-answer content at 102.427 s. Its six embedded tests passed when actually executed. An independent single-use-iterator test failed: the function iterates dependencies twice. Coding acceptance is still OPEN/FAILED for that input contract; it is not claimed correct merely because its own tests passed.
- Gemma is selected in source as the conversation baseline; no live model switch has occurred yet. Its selection record explicitly limits the quality review to conversation.
- `python -m unittest discover -s tests -q`: 34 fixture-based tests passed in 4.718 s, including streamed Discord edits, partial-send failures, delivery history updates and transactional WebUI settings rollback. Node voice pipeline: six offline tests passed. Neither suite proves live Discord/voice behaviour.
- Speech runtime installation completed on the SSD. An incompatible transitive PyAV 19 release broke Faster Whisper's decoder; PyAV 16.1.0 was verified against its source and pinned. Small English and Medium English each transcribed all nine studio samples without word errors after normalising case/punctuation. Small: 2.205–2.421 s; medium: 6.712–7.366 s, CPU int8, two threads. Both GPU warmups failed and fell back to CPU. This misses the approximately one-second STT target; it is not a noisy-Discord accuracy result. Distil and TTS comparisons remain running.
- Current space/ownership recheck at 00:28 UTC: SanDisk mounted, 739 GiB available; Docker NVMe 307 GiB available; GrevMind owned by 999:1000. No daemon storage reconfiguration.

Privileged container build/Compose validation, actual WebUI/Discord migration, installer idempotency and live voice acceptance are still outstanding.

## 26 October 2026

Only the shared-core source is being replaced. Live WebUI/Discord migration is not yet complete. No cloud AI code or AI-provider keys exist in the replacement core.

### Completed checks

- Hardware inspection: P2000 5120 MiB; K2200 4096 MiB; both visible and idle at 19:08 UTC. Six physical i5-8500 cores; 119 GiB RAM available; 799 GB SSD space available.
- Official llama.cpp b11905 CUDA 12.8 assets verified by their upstream SHA256. An OpenMP dependency was extracted under the SSD, not installed into ZimaOS. Separate CUDA_VISIBLE_DEVICES probes listed only the intended P2000 or only the K2200. This proves enumeration, not successful model inference on either card.
- Existing backup.py completed at 19:21:44 UTC, restore_integrity=ok, with two WebUI users and ten chats; Discord databases are also snapshotted by that tool.
- `python -m unittest discover -s tests -q`: 27 tests passed in 4.655 s on the Windows development host with local sockets enabled. Providers were fixtures. Coverage includes all supplied turns (101-turn fixture), bounded older-history summarisation, isolated style examples, annotations excluded from future model context, separate adapter authentication, SSE framing, mode overrides, public server isolation, three-speaker event/delivery history, duplicate-event rejection, voice quiet handling, incomplete provider streams, generation budget cutoffs and failure logging.
- Compose YAML parsed with PyYAML 6.0.3 and contains core, llama and optional Discord services. This is not Docker Compose validation; that remains pending privileged access on ZimaOS.

### Not established

- First raw-persona baseline, Qwen3-30B-A3B-Instruct-2507 Q4_K_M: five turns completed. Median decode 14.37 tokens/s; worst warm first content 0.701 s; first uncached request 9.833 s; process RSS 17.78 GiB; P2000 allocation 2017 MiB. Server startup took about 23.5 s before readiness. These exclude client speech latency and do not prove concurrent/multi-chat cache performance. Callback/correction worked, but the model invented a past personal incident for a joke and was too verbose. Quality FAILED; not deployed. Newer candidates remain in progress.
- Qwen3.6-35B-A3B UD-Q4_K_M raw-persona comparison: five turns completed, median decode 16.17 tokens/s, worst warm first content 0.655 s, uncached first content 11.491 s, P2000 2671 MiB. The same question repeated four times and a repair detail was invented; quality FAILED. With the approved examples through the actual core, all ten synthetic turns completed, warm first content 0.538–1.243 s. Style and the dropped-spanner callback improved, but it contradicted the tap correction and inferred an unconfirmed washer repair. This is not a passed web acceptance test or a deployed model.
- `node --test voice/test_pipeline.mjs`: six offline tests passed in 84.981 ms. Tests cover early sentence delivery, decimal/code handling, interruption during synthesis/playback, UTF-8 SSE framing and incomplete stream rejection. They do not establish Discord encryption, audible output or end-of-speech latency.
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

- Qwen3.6 deep-mode test: unrestricted reasoning consumed all 4096 output tokens and failed after 303.725 s. With the verified b11905 reasoning_budget_tokens setting at 1024, it completed in 158.405 s (first answer content 85.631 s), with 2082 total generated tokens. Actual generated-code execution: five of six model-authored tests passed; its supposed diamond test expected an incorrect ordering. Independent tests: a proper diamond passed, single-use dependency iterators FAILED because the model consumed them twice. Coding acceptance FAILED; no live deployment.
