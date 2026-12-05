# Voice integration — 25 October 2026

GrevMind Piper is running in a dedicated container using the existing immutable local linuxserver/piper image, explicit en_GB-alan-medium voice, one CPU and 1 GiB RAM. Existing stopped app-store Piper and Hermes containers were not changed. Generated a valid 5.24-second WAV through the live Wyoming service.

The modular speech API adapter is implemented and uploaded, but its production container still requires setup-voice-api.py to be executed with sudo. It uses the already-installed Open WebUI Python image, non-root UID 999, read-only root filesystem, no capabilities, private bearer key, a shared GrevMind network and loopback-only host port 18872. No new package/image download is required. The deployment checks ffmpeg availability before making changes.

Tested on server with an ephemeral loopback HTTP listener against live Piper: unauthenticated request rejected (401), model discovery succeeds, invalid text rejected (400), busy request rejected (429), and authenticated speech returns a valid nonempty WAV. MP3 conversion remains to be tested inside the deployed image. The test did not change Open WebUI settings.

Open WebUI audio configuration, Faster Whisper transcription, secure-context microphone access, shared text/voice conversation testing and a full two-way voice call remain outstanding. Speech generation alone is not two-way voice integration.

Hermes installed source confirms API approval routes and X-Hermes-Session-Key support. No runtime approval or memory isolation test has passed yet. Hermes diagnostics show normal SIGTERM shutdown, no OOM flag, and no enabled messaging platform in the captured log. This does not establish who stopped it. Current local chat model/context remains unsuitable as an assumed full agent backend; model/tool capability and context must be tested before routing real tasks.
