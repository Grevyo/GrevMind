# GrevMind

Local conversation across Open WebUI and Discord, with one shared personality, history preparation, normal/deep routing policy and model client. No cloud AI integrations or paid AI credentials.

## Rework status

Gemma 4 26B-A4B now serves Open WebUI and Discord text through the shared core. An actual ten-turn WebUI conversation completed, and the owner confirmed audible Discord voice replies using Lewis. The user accepted approximately 3.3-second warm text starts on 27 October. Actual voice starts measured 10.7–23.7 seconds and still need improvement; interruption, group behaviour and coding edge-case acceptance remain open. The previous small-model/router services are stopped, with saved data and rollback sources preserved. Historical implementations and one-off scripts are in archive/.

Step 1 inspection on 26 October 2026 found an i5-8500 (six cores), 125 GiB RAM, a Quadro P2000 (5 GiB) and Quadro K2200 (4 GiB). Both GPUs were detected and idle. The SanDisk volume was mounted with 799 GB free. The existing Discord bot depended on a stopped app-store Ollama endpoint and reported a connection error. Several unrelated applications were already stopped; their causes have not been established.

## Layout

- grevmind/: shared local core; adapters must call this service instead of their own models.
- config/SOUL.md: the shared identity.
- config/: real versioned settings and explicitly optional example templates.
- compose.yaml and .env.example: deployment sources, with secrets only in the server .env.
- tools/: maintained installation, backup and benchmark utilities.
- tests/: isolated behaviour tests; never evidence of live model quality.
- archive/: historical implementation and notes, excluded from the active image.

## Boundaries

The P2000 is reserved for a measured RAM-expert/GPU-attention llama.cpp candidate. Models must never span the two cards. The K2200 may run a routing model only after compatibility and timing are measured; plain rules are the initial baseline. No app-store inference endpoint is used by the replacement core.

Text and voice share public server context. Private web conversations/profile are not included in Discord context. Voice raw audio must remain transient; conversation dataset collection is disabled unless approved separately.

No model is selected simply because it fits RAM. Candidate benchmarks report complete conversation samples, first-content latency, decode speed, RAM, VRAM, and cache behaviour. Gemma measured 12.823 generated tokens/s and 2.408–3.533 s warm first content with the approved style. The original <2 s text target was relaxed by the user; the <2.5 s voice target is still unverified and is unlikely with sequential transcription, Gemma generation and synthesis at these measured speeds.

Deployment and verification: [docs/deployment.md](docs/deployment.md). Actual results and unfinished acceptance checks: [docs/rework-validation.md](docs/rework-validation.md).

The installed text update adds account-ID-based speaker/reply/mention context, optional consideration of group activities and statements, and locally configured account-specific banter. The owner also installed eight approved fictional group examples and simpler speaker labels. Its seven-case model review joined flatpack and quiz banter and left private coordination and settled plans alone, but still missed ranked-game banter; the quiz response also assumed a pub without evidence. The 54 fixture checks cover mechanics, not conversational quality. Live group judgement is not accepted as complete. See [group participation](docs/discord-group-participation.md).

Research is enabled at code revision 0b68fd4d9208bea0653da03b6f1f58f61c950353 after actual search/page checks, the corrected hostile-page fixture and a deliberately stopped search service. The 74 software checks pass. Text replies append actual retrieved links and acceptance reports retain tool excerpts. Actual-source alignment was reviewed, but news publisher quality, latency and live cross-surface delivery still need work. Coder research waits for the owner's OK; generated code cannot run before later sandbox approval. No new model weights, training or dataset collection is included. See [research tools](docs/research-tools.md).

The owner chose source quality before coder work. Source-policy version 1 was installed at 86ae26dede814ce38b85913cbf88880ab4b87956, but its mechanical gate wrongly counted an Australian live blog toward a UK briefing. Its news answer admitted the evidence was insufficient. The next staged correction adds an explicit model-selected UK scope, dated section-focused queries, stricter readable-evidence checks, per-source bulletin dates and a test-only updater option. Source relevance/fact quality and speed remain unfinished. See [version 1 results](docs/research-source-quality.md) and [the relevance correction](docs/research-source-relevance.md).

The owner's test-only run then failed safely under search-engine errors/rate limits and another promise-only page response. The current candidate uses fixed official publisher feeds for broad UK headlines, explicit native action selection with a bounded retry, and direct image-source hash checks before generation. Topic searches still use SearXNG. Real local replies and remaining latency/coverage limits are recorded in [research reliability](docs/research-reliability.md). This candidate has not replaced the live services.

The owner subsequently verified the exact candidate images: image hashes/policy 3, UK headlines, topic search, supplied-page reading, no external call for banter and honest no-evidence handling completed. The news/technical answers align with saved excerpts. Banter still used the unwanted AI/hands line and first content was roughly 7–9 seconds. Promotion is staged for owner approval and reuses those immutable images rather than rebuilding/repeating model tests. See [reviewed promotion](docs/research-reviewed-promotion.md).
