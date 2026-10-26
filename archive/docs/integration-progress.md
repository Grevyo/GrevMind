# Integration progress — 25 October 2026

## Existing project preserved
Open WebUI v0.12.4 on http://192.168.1.2:8888 is healthy after ZimaOS update. Separate grevmind-ollama remains healthy per user-provided container inventory. No unrelated app containers or Docker daemon settings were changed.

Hardware: i5-8500 / 6 cores, 125 GiB usable RAM, P2000 5120 MiB, driver 580.105.08. SanDisk: 818 GiB available at inspection. NVMe /DATA: 332 GiB available. Load around 6 on six cores; another Ollama process was using significant CPU. No new heavy inference workloads installed.

## Implemented and tested
- tools/backup.py deployed under existing code/tools.
- Online SQLite backup API captures committed WAL content, validates integrity, archives identity/config, deployment .env and uploaded files, then performs a restore-integrity test before publishing.
- User-owned archive permissions protected with umask 077; secrets are never printed.
- Live first backup succeeded. At capture, there were zero users/chats/memories.
- Isolated fixture verified committed WAL records, exclusion of uncommitted writes, identity-file inclusion and successful SQL restore.
- User crontab schedules backups at minute 17 every six hours; existing jobs preserved. crond process confirmed running.
- No automatic archive deletion. Capacity floor prevents starting SQL snapshots with very low disk space. Monitor storage.
- config/SOUL.md saves GrevMind identity independently of a framework; it is NOT yet activated in Hermes.
- tools/audit.py provides a root-run read-only inventory; emits environment key names, never secret values. Hermes config summary omits credentials.

## Backup limitations
Current protection covers Open WebUI SQL conversations/accounts/memory and configuration/uploads. Hermes is not yet backed up because its data belongs to UID 10000 and is inaccessible to the SSH user. Vector indexes are excluded and need rebuilding; no atomic snapshot across external services is claimed. Same-disk backup cannot protect against SSD failure. Restore tests currently cover archive SQL integrity and an isolated fixture, not a live app/container restart with real chat.

To restore, stop only GrevMind web, preserve current data, inspect manifest, restore into a staging directory, verify integrity, then replace the intended DB and associated files with matching ownership. Do not restore by blindly extracting archives over a live database. No automatic destructive restore command is provided.

## Inventory from user
Running: Hermes nousresearch/hermes-agent:v2026.6.5; linuxserver/piper:2.5.2; both GrevMind services; app-store ollama:0.9.5; Immich; Portainer/Dozzle/Tailscale and others.
Stopped: OpenClaw icewhaletech/openclaw:2026.5.7; coach containers and other unrelated apps. One Cloudflare container restarting. Do not restart unrelated services as part of this work.

Hermes publishes 8642/9119 and Piper 10200. Both Hermes API probes and a Wyoming describe probe to Piper were reset; running container status does not prove application readiness. No unauthenticated API response or working synthesis has been established.

## Architecture decision, pending installed-runtime verification
Keep Open WebUI and the existing GrevMind Ollama. Prefer evaluating already-installed Hermes first: upstream documents OpenAI-compatible chat, memory and profile scoping, customizable identity and API approvals. OpenClaw is an alternative with documented sandbox/exec approval policies, but adding both duplicates the agent role.

Current Hermes docs may describe features newer than installed v2026.6.5. Verify installed capabilities and approval behaviour; do not assume latest upstream APIs exist. Hermes docs describe a 64K minimum agent context. Current GrevMind Qwen2.5 1.5B uses 2K and is only a chat baseline. Keep working chat while evaluating suitable tool-capable models; no paid endpoint configured or approved.

Text and voice must use one authenticated conversation. Piper speaks Wyoming TCP, not OpenAI HTTP; requires a modular adapter. Faster Whisper CPU/int8 is the initial speech-recognition candidate to avoid GPU competition; benchmark and cap threads before enabling. Browser microphone use needs a secure context (HTTPS or localhost); LAN HTTP alone is insufficient. Do not expose new public ports or add insecure browser flags. IndexTTS2 remains disabled pending a hardware benchmark.

Do not add RAGFlow/AnythingLLM/WeKnora or another vector store yet. Evaluate built-in Hermes memory first. Do not install OpenHands until core identity/session/approval isolation is tested; then only isolated development workspaces/branches, no broad host shell or Docker socket given to the conversational agent.

## Outstanding blockers and tests
- SSH key works; sudo requires password in a user-visible authenticated session.
- User must run read-only tools/audit.py once to inspect exact Hermes mounts/runtime configuration.
- Open WebUI has no user account yet; owner must create administrator account with private password.
- Test real chat, login persistence, restart/container recreation, per-user memory correction/deletion and backup restore.
- Connect Hermes only after its API, model, session scoping and approval controls are verified.
- Implement and test Piper adapter, Faster Whisper, shared text/voice session and secure microphone access.
- Tool execution, GitHub permissions, coding sandbox, tasks and source-backed search remain unimplemented.

## Sources checked
- https://hermes-agent.nousresearch.com/docs/user-guide/messaging/open-webui
- https://hermes-agent.nousresearch.com/docs/user-guide/features/api-server
- https://github.com/NousResearch/hermes-agent/blob/main/website/docs/guides/local-ollama-setup.md
- https://docs.openclaw.ai/gateway/security
- https://docs.openclaw.ai/tools/exec-approvals
- https://docs.openwebui.com/troubleshooting/audio/
- https://github.com/rhasspy/wyoming/blob/master/wyoming/event.py
- https://hub.docker.com/r/linuxserver/piper
