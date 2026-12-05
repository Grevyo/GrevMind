# GrevMind: project brief

GrevMind is Grev's private, local AI. It runs on a ZimaOS home server (GrevZima, 192.168.1.2) and is reached in three ways: the web dashboard (Chat, Code, Status, Blind test), Discord (text and voice), and Open WebUI. One shared personality (config/SOUL.md) and one core service sit behind all of them.

## Hardware
- i5-8500 (6 cores), 125 GiB RAM, SanDisk SSD for data and models.
- Quadro P2000 (5 GiB) is the main GPU. It runs Gemma 4 26B-A4B through llama.cpp with --cpu-moe (experts in RAM, attention on the GPU).
- Quadro K2200 (4 GiB) is for routing or small models only.
- A model must never span both GPUs.

## Layout
- grevmind/: the core (routing, history, research, idle/sleep lease for the chat model, the coder hook). Adapters call this core; they never call models directly.
- adapters/: the Discord text adapter and streaming. voice/ and speech/ handle Discord voice (speech to text and text to speech).
- research/: web research broker (SearXNG plus fixed publisher feeds, page fetching and extraction).
- dashboard/: the web app. It is a plain Python http.server, with no framework.
  - server.py: routes, sign-in, status data. The shared header is injected at <!--GM-HEADER-->. Pages are read at startup.
  - chat.py: chats in SQLite. Replies run on a background thread, so closing the page doesn't stop them.
  - ui.css and ui.js: the shared look and the shared sidebar (folders, pins, archive, sounds).
  - chat.html, code.html, index.html (Status) and rate.html (Blind test).
- workbench/: the Code side.
  - server.py: projects as git repos, runs, checkpoints, undo, plans, folders and archive.
  - agents.py: the Codex, Claude Code and local coder CLIs.
  - planner.py: GrevMind routing (Gemma triage), Cloud mode (Sonnet or Sol picks Opus, Astra or Sol) and the plan writer.
  - roster.json: what each model is good for and what it costs.
- zimaos/: the ZimaOS app compose file (grevmind-dashboard.yml).
- tests/: unittest suites. Run `python -m unittest discover -s tests`.
- archive/: old code. Don't build on it.

## Rules that never bend
- Discord is local-only forever. Never send Discord content to a cloud AI.
- No cloud or paid AI anywhere except the Code side's agents (Codex, Claude), which Grev approved.
- Never commit or print secrets: .env, the dashboard key, the workbench token, chat.json keys, OAuth files. Don't commit model files, chat data or USER.md either.
- Code that a model generates is never run automatically for the user (the "coder never runs code" promise in Chat).
- Don't run the old install.sh.
- Raw voice audio stays transient. No dataset collection.

## How Grev likes it
- Plain, friendly UK English in anything the user reads. No jargon in UI text.
- The UI uses sharp corners only (no rounded corners or bubbles), the dark palette and tokens from ui.css, and the same header on every page. It must work on a phone: 16px gutters and no sideways scroll. On a phone, tapping beside the sidebar closes it.
- The Content Security Policy is 'self'. Use no CDNs and no external fonts or scripts. Shared assets are served from /ui.css and /ui.js.
- Code style matches what's there: compact Python with few comments, each saying why rather than what. Use the standard library unless there's a strong reason not to.
- Keep changes small and test them. Add or adjust a unittest for behaviour changes. UI changes should be checked in a browser at desktop and phone width.

## Deploying (done by Grev or Claude Code on his PC, not from this workbench)
- The dashboard and workbench live in /DATA/AppData/GrevMind-Dashboard/{dashboard,workbench}, with a mirror in /media/SSD-SanDisk/GrevMind/code/rework/.
- Restart with `casaos-cli app-management restart grevmind-dashboard`. The dashboard is on port 8899.

## Open work
- Pick the local coder from the benchmark (qwen3-coder-next@p2000 scored 9/12), deploy compose.coder.yaml and set CODER_GPU_UUID.
- GPU sharing: the coder may borrow both GPUs only after Discord has been quiet for 15 minutes.
- Planner: run steps in parallel when they touch different files, and learn from outcomes.
- Discord voice latency (currently 10–24s to start) and group banter quality.
