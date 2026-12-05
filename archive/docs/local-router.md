# Local router — 26 October 2026

## Implemented

A separate GrevMind-owned OpenAI-compatible routing API presents one GrevMind-Auto model. Streaming requests get an immediate acknowledgement, then a route status and streamed answer. Nonstreaming requests return a standard completion. Identity and the primary user's curated profile follow native model routes; memory requests go to the existing Hermes profile.

Routes: Qwen2.5 1.5B for short conversation; Qwen2.5 Coder 3B for code proposals; Qwen3.5 2B through the existing long-context alias for reasoning; Hermes for memory. Obvious task types use rules; ambiguous longer requests use a constrained local model classifier. Manual /fast, /code, /reason and /memory overrides are supported. Routes select from available tested models, not an objectively proven best model for every task.

Cloud calls, shell commands, file execution, repository mutations and web browsing are not implemented by this service. Specialist code is a proposal only. No model decision can grant execution rights. Actions remain unavailable pending an isolated, approval-controlled executor. No OpenHands, extra knowledge stack or IndexTTS2 installed.

The memory route buffers a requested write's final answer and checks the exact session's actual memory-tool result before saying saved. Another session's success, a false model claim, or a staged approval cannot confirm storage. Unverified writes are reported honestly and tasks marked needs_attention. This verifies tool success, not semantic correctness of all saved facts. General automatic extraction remains model-dependent.

SQLite task state records queued/running/complete/failed/cancelled/needs_attention; restart marks unfinished tasks interrupted. It does not automatically resume actions. Same-owner requests are serialized to reduce model-memory competition. Other applications still share the physical GPU and CPU.

## Validation before Docker deployment

- Unit/integration fixture tests passed: authentication, forwarded cross-owner denial, unapproved model/tool rejection, route policy, dated age formatting, acknowledgement before provider completion, SSE completion and persistent task status.
- Memory tests rejected false text-only success, other-session success and pending approval; accepted an exact-session tool success.
- Live routes completed through the complete HTTP router against real local engines. Acknowledgements arrived in 0.011–0.024 seconds. In this test fast took 2.62 s, coding 14.59 s, reasoning 59.58 s, memory 54.38 s; these are individual end-to-end tests including model switching/prefill, not stable latency promises.
- Dedicated coder native smoke test: 33.11 tokens/sec, about 2.4 GB GPU memory at 8192 context, generated Python parsed. Generated code was not executed; correctness is not established by syntax alone.
- Constrained local model classification returned a valid allowed route.
- Live exact-session memory confirmation guard returned verified saved status for a previously requested real preference.
- Expanded task-history backup restored correctly in an isolated fixture.

## Deployment

Run sudo python3 /media/SSD-SanDisk/GrevMind/code/tools/setup-router.py after reviewing it. It reuses the installed Python-capable WebUI image and downloaded model, with non-root UID, read-only container filesystem, dropped capabilities, no Docker socket, restricted data mounts and a loopback-only host API port. Its private model is bound to the sole administrator and installed access-control checks deny other accounts before connecting. Existing providers and accounts are preserved.

The script runs real container tests and then backs up data before briefly restarting only GrevMind web. Refresh and select GrevMind Auto when it succeeds. The production router has not yet been deployed at the time this record was written; browser streaming still needs verification after deployment.

Deployment rollback: configuration is saved in config/router-connection-before.json. Preserve current data and restore only intended provider settings with a backup and controlled WebUI restart; stop only the router project if required. Do not reset or delete conversations. No destructive rollback is automated.

## Remaining product work

Multi-user agent profiles and workspaces, isolated approved coding execution, GitHub workflow authorization, source-backed search, deterministic profile management and full browser two-way voice remain incomplete. Admin-only routing is a staging policy; do not grant other users the primary owner's shared memory profile. Paid providers remain disabled by explicit user preference.
