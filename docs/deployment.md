# Deployment and verification

The root compose.yaml is the new deployment source. It runs a pinned llama.cpp runtime image and the common core; the Discord adapter is an explicit optional profile. Existing installations are not overwritten by the source restructure.

## Before applying

1. Check GPU/container/SSD inventory. Do not unload another application's model or change its GPU settings automatically.
2. Run tools/prepare_runtime.py to obtain the verified CUDA 12.8 release under /media/SSD-SanDisk/GrevMind/runtime/b11905. The standalone library probe must succeed.
3. Run tools/benchmark_models.py with the source config directory. Read the full JSON conversations and actual server logs, including CPU/GPU buffers and timings. The benchmark is temporary and stops its own model process on completion.
4. Select only a measured candidate with tools/select_model.py CANDIDATE --quality-reviewed. It checks complete replay/timing evidence and same-model deep-mode capability. This does not deploy anything.
5. Stage the exact branch files under /media/SSD-SanDisk/GrevMind/code/rework, preserving the real compose/config/source structure. Never copy .env, private profiles, model weights, recordings or live databases into Git.

## Installer

```sh
cd /media/SSD-SanDisk/GrevMind/code/rework
sudo sh install.sh
```

Without --apply this is a preflight only, with no file or container changes. Until a benchmark-selected model exists the expected result is STOP: no benchmark-selected conversation model; deployment refused.

```sh
sudo sh install.sh --apply
```

This performs a consistent database/config backup, preserves or creates local adapter keys in .env, validates Compose and builds/applies only the new llama/core services. The pinned binary assets are packaged in an Ubuntu 24.04 container, with an explicit single-card NVIDIA device request, CUDA_VISIBLE_DEVICES and split-mode none. The model directory is read-only. No host packages or Docker daemon settings are changed.

The installer is resumable after build/download failures and never overwrites existing adapter keys. A repeat with identical configuration should reuse build layers and preserve running container IDs, but that must be verified live; no passed idempotency claim exists yet.

## Open WebUI

The maintained installer also supports `--apply --connect-web --discord`. It prompts privately for the primary owner's existing WebUI administrator email/password, uses WebUI's supported settings APIs, backs up the prior connection settings, and restores those settings if verification fails. It never fabricates a JWT or writes WebUI SQL. Password/session tokens are not saved. A narrow Compose overlay enables authenticated user-ID forwarding on the existing WebUI service if needed; this may briefly restart only GrevMind WebUI.

After the new WebUI connection generates through the shared core, the installer builds the thin Discord adapter before stopping the old bot. If the new gateway fails readiness, it restores the previously running old bot. Only after both migrations succeed does it stop the unused GrevMind CPU model, old router, agent and old Ollama service. App-store Ollama and unrelated applications are not altered. The original services and saved data remain available for rollback. This migration was executed successfully on 27 October; actual group conversation acceptance remains pending.

Background title, tag, follow-up and autocomplete generation are disabled by the connection migration so these auxiliary requests do not queue ahead of conversation or replace its cached prompt. Existing audio settings are preserved. The shared model becomes the default; an already open chat may still need its model picker refreshed.

Use its administrator Connections settings to add the local OpenAI-compatible provider `http://grevmind-core:8000/v1` on grevmind_default, with WEB_API_KEY from the private server .env. Expose/select only grevmind once the new connection is verified. Existing WebUI provider configuration is persistent; do not assume changing an environment variable replaces it. No tool here writes into webui.db.

For owner profile use, enable forwarding of the authenticated WebUI user ID and set PRIMARY_USER_ID to that exact owner. The optional confirmed profile belongs in /media/SSD-SanDisk/GrevMind/config/private/web-profile.md. If the owner header does not match, no profile is injected. Never mount that directory into Discord.

## Discord

The thin Python text adapter calls the same core endpoints with a separate local key. It does not call any Ollama or llama.cpp backend directly and has no personality prompt. Participation decisions and public transcripts belong to the core in core/public.sqlite, with distinct speaker names and clean assistant text. The event and delivered-reply endpoints are also the interface for voice, including shared quiet/follow-up state. The Discord adapter has no private profile/database mount. Existing channel-v2.db remains intact until an explicit transcript migration is reviewed; no private web-memory import is performed.

Stop only the old grevmind-discord before enabling the new profile, to avoid two text responders. Verify new gateway identity, permitted server/channel, message delivery and routing source attribution. Roll back by stopping the new adapter and starting the original container; do not delete either transcript database.

## Tests and evidence

```sh
python3 -m unittest discover -s tests -v
```

These are fake-provider behavioural tests. They do not establish live quality or latency. Real model, WebUI, Discord and voice acceptance results are tracked separately in docs/rework-validation.md.

Docker logs rotate at 10 MB x 3 using the local driver. The core emits routing metadata without conversation text; the same decisions are recorded in core/routing.sqlite. Docker-managed logs/images stay at the existing Docker root; application databases, runtime assets, model files and backups remain on the SSD.

## Optional speech and voice profile

Speech is separate from the chat image. config/speech.json refuses startup until a measured profile is selected. Prepare the SSD-only benchmark runtime with tools/prepare_speech_runtime.py; run tools/run_speech_bench.py --stt-manifest /media/SSD-SanDisk/GrevMind/research/stt-test-input/manifest.json and separately --tts. STT models run in separate processes, use two CPU threads and report cold warmup separately from warmed utterances. The K2200 is the only visible GPU for these probes; incompatible CUDA execution falls back to CPU int8 and is reported explicitly. No host packages or running services are changed. Public speech samples are attributed in their manifest and do not represent noisy Discord audio.

The optional voice Compose profile contains a CPU speech service and a Discord voice adapter. It is not enabled by the default installer. GPU STT would require a measured GPU-specific deployment configuration; the CPU profile does not pretend to expose a GPU. The speech service only loads cached models and read-only weights. Native audio processing uses RAM and a small tmpfs, never a persistent raw-audio directory.

The voice image pins Node 24.22.1 and locks discord.js 14.27.0, @discordjs/voice 0.19.2, @discordjs/opus 0.10.0 and the resolved DAVE dependency. Its image build verifies native Opus and DAVE imports. It registers guild-only /join and /leave commands, never auto-joins, and only handles voice; the Python adapter still handles text. Both call the same core, event history and participation policy. On /join it checks the caller's voice channel, bot permissions, speech/core readiness and the presence of a DAVE session. Actual receive/decrypt/send testing is still mandatory.

Audio is decoded per speaker with a 30-second utterance and eight simultaneous receiver limit. VAD and STT run before any model response. A new speaker interrupts queued/playback audio immediately; late synthesis results are discarded. Completed spoken sentences alone are acknowledged into public history. Logs contain routing/performance metadata, not tokens, transcripts or waveforms. The received-vad-end-to-player-start metric measures received audio frames through the Discord player state. It is not an external mouth-to-ear measurement and cannot by itself establish physical end-of-speech latency.

The measured profile is now selected: cached base.en CPU int8 and Kokoro Lewis, with existing authenticated Piper fallback. F5 was measured and rejected for this CPU configuration. See speech-measurements.md.

After staging checked branch source, run:

```sh
sudo sh /media/SSD-SanDisk/GrevMind/code/rework/install.sh --apply --voice
```

This backs up data, applies the current core, builds the optional speech/voice images, reuses the existing private speech key, and waits for gateway/speech health. It does not ask for WebUI credentials again and does not join a call automatically. Speech selection and cached assets must exist before any mutation. No conversation model download is involved. A failed voice build leaves the text services available; inspect rotated logs and retain old speech services for rollback.

Once ready, an authorised server member can join a voice channel and invite GrevMind with /join; /leave disconnects it. Real people must verify receive/send, silence, interruption and measured response latency. Do not manufacture a passed call from offline tests.

WebUI audio settings are preserved by default. After the speech service is healthy, an administrator can point its OpenAI-compatible TTS base URL at http://grevmind-speech:8001/v1, retaining the existing private TTS key. The compatible speech endpoint uses that key, while Discord PCM/transcription endpoints use the distinct Discord adapter key. This switch is not performed by --voice.
