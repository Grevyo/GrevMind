# GrevMind

Local conversation across Open WebUI and Discord, with one shared personality, history preparation, normal/deep routing policy and model client. No cloud AI integrations or paid AI credentials.

## Rework status

The integration-foundation branch is being rebuilt. Gemma 4 26B-A4B is selected in source after three measured MoE comparisons and a ten-turn replay using the approved style examples. The user accepted approximately 3.3-second warm starts on 27 October. This selection is for conversation: coding edge-case and live voice acceptance remain open. The old deployment and one-off scripts are in archive/. The selection does not by itself mean the replacement is deployed.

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

No model is selected simply because it fits RAM. Candidate benchmarks must report complete conversation samples, first-content latency, decode speed, RAM, VRAM, and cache behaviour. Targets are 8 generated tokens/s, <2 s warm first content, and <2.5 s end-of-speech to first voice audio; these are unverified acceptance targets, not promises.

Deployment and verification: [docs/deployment.md](docs/deployment.md). Actual results and unfinished acceptance checks: [docs/rework-validation.md](docs/rework-validation.md).
