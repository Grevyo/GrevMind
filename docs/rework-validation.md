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

- Python fixture suite: `python -m unittest discover -s tests -q`, 40 passed in 6.384 s. Coverage includes history, owner/adapter isolation, public decisions, incomplete streams, delivery history, supported WebUI API rollback, optional reply streaming before completion, visible web-footer cleanup and separate speech-key authentication. Providers are fixtures.
- Node: `node --test voice/test_pipeline.mjs`, six offline tests passed in 88.452 ms. Early sentence delivery, interruption, SSE framing and incomplete-stream handling are covered.
- The live installers validated Compose and built the chat/model/text and optional speech/voice images. Both speech and voice processes are running, and Discord registered the two commands. Later source corrections are explicitly staged until rebuilt.
- Backup integrity was checked by the installer before migration. No direct WebUI SQL writes. Docker-managed image layers/logs stay on the existing NVMe Docker root; application data/assets remain on SanDisk.

## Outstanding live acceptance

Correct complete deep coding answer; three-person Discord text conversation; voice interruption and quiet behaviour; two-person unrelated conversation remaining silent; same-style cross-surface answers; full installer rerun preserving service IDs; unrelated app workflows and sustained idle CPU check. None is marked passed from unit tests or synthetic speakers.

## Actual browser and first audible call, 27 October at about 08:00 UTC

The owner signed in to the browser and ran the optional voice installer. Its build finished; speech.server and the Node voice gateway are running. An authenticated read of the Discord application API returned registered commands join and leave, without posting any test messages. The owner invited the bot and confirmed an audible reply. The routing ledger records the real discord-voice request as complete, 21.526 seconds, 948 prompt tokens and 11 completion tokens. This is model-request completion time, not end-of-speech to first audible audio. WebUI traffic overlapped, so isolated warm voice timing and interruption tests are still pending.

The actual WebUI browser ran all ten synthetic conversation turns. Correction, short banter, explanation, topic change, spanner/bin callback, drip-only callback six turns after the correction, and refusal to invent age/job/medical facts all worked. Full transcript and screenshot were saved to the user's outputs directory. Opening banter implies a shared experience of the dripping sound that was not supplied; the transcript is provided for the owner's style judgement rather than labelled perfect.

The first browser request failed in 0.0015 seconds while the installer restarted the model. A fresh conversation then completed all ten turns. That failed attempt is retained in the report. The run is a real front-end quality check, not an isolated latency benchmark: builds and a voice request overlapped it.

The browser visibly rendered the internal HTML comment markers around model footers. Web replies now render a plain Markdown model footer and strip that metadata when history returns. Discord's internal delivery framing and footer-free voice remain unchanged. The correction was installed and verified in a fresh browser reply on 27 October: “Ready.” with a clean model footer, complete in 5.103 s and first content at 4.951 s. Existing saved replies retain their original text.

The owner supplied actual voice logs: received-VAD-end to player-start was 23.742, 16.606 and 10.706 seconds. Warm transcription was 0.804–0.918 seconds; the first STT invocation took 4.261 seconds. No interruption was recorded for those three completed replies. These miss the original 2.5-second target substantially.

Two causes are evidenced: the optional 'consider' path buffered the whole reply (21.525 s to expose its first content), and the recognizer transcribed one addressed greeting as 'Graph Mind', which was marked silent. The installed correction streams optional replies as soon as they differ from the silence control marker and supplies GrevMind as a supported recognizer hotword. A fresh call is needed to measure effects. No post-fix speed or name-accuracy improvement is claimed yet. The direct voice case still took 6.715 seconds to first model content even without an optional buffer, so this correction alone does not establish the target.

The owner applied code revision 7126c5fcfb3c02c2aa14cec8aae212232ecf36bd. Backup grevmind-20261027T101044.295151Z.tar.gz reported restore_integrity=ok, two users and twelve chats. Core/speech rebuilt and became healthy, the voice gateway became ready, and the model container remained running. This changed-source deployment is not full installer idempotency acceptance.

WebUI administrator audio settings were changed through its UI to the local grevmind-speech endpoint, model kokoro and voice bm_lewis. The existing key was retained; values were verified again after reload. Audible browser playback is still pending. No browser model or speech requests are being generated during the requested post-fix voice test.

## Primary sources used

- https://huggingface.co/Qwen/Qwen3-30B-A3B-Instruct-2507
- https://huggingface.co/Qwen/Qwen3.6-35B-A3B
- https://huggingface.co/google/gemma-4-26B-A4B
- https://github.com/ggml-org/llama.cpp/blob/b11905/tools/server/README.md

Pinned quantized revisions and selection evidence are in config/candidates.json and config/selection.json.

## Group personality follow-up, staged on 27 October

The installed group review at c783189b47fe89c8caef3823c6d3e84299010212 missed unaddressed ranked banter. The owner then chose personality work before training and approved eight additional fictional group examples for testing. A candidate using compact identity labels and those examples joined five of six sampled activity opportunities across initial and unseen cases, and left four private coordination samples silent. It still made unnecessary remarks in both settled-booking samples. This candidate was subsequently installed at 9bd34a5ce0995e1c08b892a6d3b1933d0cefa2ba; it is not accepted as finished.

The selected candidate did not leak participant headers in twenty initial/holdout outputs. Eight final requests using the revised Core checked fictional-example separation, rename/copycat identity recall, mentioned target versus author, and lack of stream access, with two requested seeds per case. The earlier JSON-header candidate leaked headers and was rejected. Alternative sampling did not clearly improve the replies and was not selected. Weights and production sampling remain unchanged.

54 software fixtures passed in 7.350 seconds; real model output remains separately reviewed. Warm unseen-case first content was about 3.3–5.8 seconds and the cold prefix 16.4 seconds. See docs/discord-group-participation.md for scope and limitations. The seven-case installed probe retains the original missed opportunity and adds a settled exchange that should be silent. No Discord messages were sent by these evaluations, and voice acceptance is deferred.

The owner applied that revision on 27 October. The backup integrity check passed with two users and twelve chats; model remained running, core/text rebuilt and the gateway connected. Its installed seven-case probe joined flatpack and quiz activity and stayed quiet for private coordination and a settled booking, but still missed ranked banter. The quiz response unnecessarily assumed a pub. Renamed-account banter was sharper and the copied-nickname factual answer was useful. First content in the four answering cases was 2.759–5.288 seconds. The exact report is core/acceptance/group-probe-20261027T181253Z.json. Core/WebUI health endpoints responded after installation; no further generation or Discord test messages were sent by the follow-up health checks.
