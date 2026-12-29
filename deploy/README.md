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

- `grevmind-voice`: what the Dots speak with, on Piper's old port, 10200. See Voice below.

The wake word and speech to text services aren't part of this app and are unchanged.

## Voice

The Voice page chooses how the Dots sound. Everything runs on GrevZima's processor; only "Get it" uses the internet, for that one voice.

| | Starts speaking after | Notes |
| --- | --- | --- |
| Piper | 0.1 to 0.5 s | Alba is always kept. If another voice breaks or takes over 20 seconds, Alba finishes what was being said and the page says so |
| Kokoro 82M | about 1 s | Eight British voices. Apache 2.0 |
| A copied voice | about 2.4 s | [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai, CC BY 4.0. Only with the person's OK: its terms say so too. The recording stays in `voice/voices/own` until the voice is removed |
| Your own Piper voice | as Piper | The `.onnx` and `.onnx.json` files |

Measured on 28 December 2026 with a two-sentence answer. The voices are in `/media/SSD-SanDisk/GrevMind/voice`, and aren't in GrevMind's own backups.

`sh voice.sh` sets it up, and `sh voice.sh undo` goes back to the plain Piper from before (`grevdots-tts`, which stays installed but stopped).

## Memory

- "Remember that…" saves straight away. Things said in passing ("I really like jazz") wait on the Memory page for a yes, and aren't used until then.
- A new answer to the same thing replaces the old one, which can be put back. Forgetting removes the memory, its history and the requests that said it. Backups are cleared after about a week, so one may hold it until then.
- Using memories, and suggesting new ones, can each be turned off on the Memory page.

## Daily news

- The tablet sends what someone follows, never who they are. GrevMind searches Bing News through its own SearXNG, reads up to five articles about each, and has the chosen model sum them up. It takes about half a minute for each.
- Checked before it's sent back: every story needs a real article behind it, and a sentence with a figure that none of its articles give is left out. That can't catch a wrong word or a muddled link between two stories, so the sources are always shown.
- Only articles dated in the last week count. One with no date is left out, and so is one whose own page says it's older.
- Adverts, and pages that try to give the AI orders, are dropped before the model sees them.
- Nothing is kept here for more than a short while: the tablet keeps the days, weeks and months.
- A group (`groups` in `news/start`) is a name and up to 40 words. Every word is searched for, the model chooses up to 12 titles that suit the group's name, and each event is written up by itself, six at most. No word gets a third story before the others have had a turn, and share tips are left out. It takes two or three minutes for each group.
- Each story is written from up to 6,000 letters of each article about it, three at most. If there's too little to go on, it searches for others who wrote about the same thing. It gives a short version, a full one, and who, where, when and why. A sentence with a figure or a name that none of the articles give is left out, and a story with no article behind it, such as a video, is marked `brief`.
- Kokoro's voices are run directly, as sherpa-onnx leaves out every word that isn't on its list (names, "here's", "2027"). A word that isn't on it is worked out by espeak. If that fails, sherpa-onnx is used as before. What the tablet plays is brought up to one loudness.
- Articles are found with Bing's own news feed (`find_news`), which gives about 12 for each word with dates and real addresses. HLTV has its own feed. The search in the house (SearXNG) is only asked when the feed hasn't enough.
- The model says what each word in a list is and any other name headlines use, once until it's restarted. Then it answers yes or no for each title, 20 at a time. A group has up to 8 stories and takes about 5 minutes.
- Each source has `at`, when it came out: by its own page, or else only the day the search gives. MSN's pages are read from the public data they load, which also gives a video's words, its maker and its real address (`link`).
- A story's picture is the one its article shows of itself (`og:image`), or the video's still. Only JPEG, PNG and WebP, by what's really in the file. The tablet asks for each by `news/picture`, and they're only in memory here.
- The page reader's code (`research`) now goes out with each version, beside `hub`.
- A week's or month's (`news/roundup`) is made only from the daily stories the tablet sends, so nothing is searched for. The model is asked in steps: which stories follow on from which, which matter most, then each one by itself. Asked for it all at once, it put everything in one story. Each story is still checked for figures it wasn't given.
- If a project has the card, the news waits for it (up to 45 minutes).

Which model, tested on 28 December 2026 with the same instructions and the same articles (nine real topics and three made-up ones with traps in them):

| | Qwen Heretic | Nanbeige, abliterated |
| --- | --- | --- |
| Time for each topic | 18 s | 41 s |
| What it's like | Short and clear. Sometimes misses a smaller story | More detail, but tells the same story two or three times |
| Off-topic articles | Left out | Wrote them up as news |
| A page with a scam in it | Left the scam out | Repeated the scam's address |
| Keeps to the layout | Always | Often added notes about its own instructions |

Both wrote up adverts, which is why those are dropped first. Both made the odd mistake in linking facts. Heretic is the better of the two for this.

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

- `python -m unittest tests.test_hub tests.test_hub_server tests.test_hub_devices tests.test_hub_models tests.test_hub_projects tests.test_hub_voices tests.test_hub_news`
- `python offline/stackchan.py <grevos-agent.exe>`: a pretend StackChan through to a made-up home.
- `sh offline/run.sh <folder> <model file>`, on GrevZima: wake word to spoken answer on a network with no internet.
- `python benchmark/all.py <grevos-agent.exe> <results folder> <models...>`, then `benchmark/summary.py`.
