# GrevMind on GrevZima

| What | Where |
| --- | --- |
| Control Centre | `http://192.168.1.2:8897`, on the home network only. Sign in with the key in `/media/SSD-SanDisk/GrevMind/config/dashboard.key` (the same key as the old dashboard) |
| The address the tablet uses | `http://192.168.1.2:1234/v1`, with the same key and model name as before |
| Code | `/DATA/AppData/GrevMind-Control` (`live` is running, `previous` is the version before) |
| History, memories, settings | `/media/SSD-SanDisk/GrevMind/hub/hub.sqlite`; backups are in `backups` beside it |

Never forward port 1234 or 8897 on the router.

## What runs

- `grevmind-hub`: takes every request, keeps the history and serves the Control Centre.
- `grevmind-main`: the models, on the P2000. It has no port of its own. It knows several (the list is at the end of `docker-compose.yml`, and their names for the Control Centre are in `config.json`) but only one is loaded at a time: the one chosen under Models in the Control Centre. Swapping takes about half a minute, and requests wait for it. A model that won't load gives way to the usual one.
- `grevmind-home-1`: the model from before, on the K2200. It answers if the main one is down. It gives its graphics memory back after two minutes without a question (`--sleep-idle-seconds` in `home-1/compose.yaml`), so it's only loaded when it's needed; waking takes about 20 seconds.
- `grevmind-hub-research`, `grevmind-hub-search`: web searches.

The wake word, speech and voice services aren't part of this app and are unchanged.

## Memory

- "Remember that…" saves straight away. Things said in passing ("I really like jazz") wait on the Memory page for a yes, and aren't used until then.
- A new answer to the same thing replaces the old one, which can be put back. Forgetting removes the memory, its history and the requests that said it. Backups are cleared after about a week, so one may hold it until then.
- Using memories, and suggesting new ones, can each be turned off on the Memory page.

## Projects

- Each project has its own files, notes and chats, kept in the same database and backups as everything else. It has no access to the house.
- **Start working** gives the project's model the P2000. Until **Finish working**, or 15 minutes after the last message (`work_minutes` in `config.json`), the house is answered more slowly by the model on the K2200.
- Nothing the model suggests is saved until it's applied, and each change to a file can be undone.
- Notes are Markdown pages under `notes/` that link with `[[page-name]]`. The page lists links that lead nowhere and pages nothing links to.
- **Download it all** gives a zip of the files and notes.

## Doing things

Run these on GrevZima, in `/DATA/AppData/GrevMind-Control`:

| To | Run |
| --- | --- |
| Install it the first time | `sh install.sh`, from a new version's own `deploy` folder |
| Update | `sh update.sh`, from the new version's own `deploy` folder. It backs up first, and goes back by itself if the new version doesn't start |
| Go back one version | `sh rollback.sh` |
| Put a backup back | `sh restore.sh <file>`; with no file, it lists them |
| Take GrevMind out, so the tablet talks straight to the old model | `sh undo.sh` |
| Put it back after that | `sh redo.sh` |

None of these touch the tablet, the GrevDots or their pairing.

A new version is a folder holding `hub`, `config.json`, `benchmarks.json` and `deploy`.

## Tests

- `python -m unittest tests.test_hub tests.test_hub_server tests.test_hub_devices tests.test_hub_models tests.test_hub_projects`
- `python offline/stackchan.py <grevos-agent.exe>`: a pretend StackChan through to a made-up home.
- `sh offline/run.sh <folder> <model file>`, on GrevZima: wake word to spoken answer on a network with no internet.
- `python benchmark/all.py <grevos-agent.exe> <results folder> <models...>`, then `benchmark/summary.py`.
