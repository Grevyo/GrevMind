# Speech to text: which one hears best

Tested on GrevZima on 28 December 2026. Whisper Large v3 Turbo stays; Qwen3-ASR 0.6B wasn't better.

**These are computer voices, not real recordings.** 50 household requests, each in a different British voice, mixed with a quiet room and with a TV programme close behind. Five more clips have no speech in them. "Right" means every word.

| | Quiet room | TV on | Clips with no speech | Usual time | Slowest 5% | Memory |
| --- | --- | --- | --- | --- | --- | --- |
| Whisper Large v3 Turbo, live on the P2000 | 43 of 50 | 12 of 50 | silent on all 5 | 1.15 s | 1.26 s | about 1 GB |
| Qwen3-ASR 0.6B (Q8), K2200 | 41 | 0 | words on 1 | 0.98 s | 1.46 s | about 1.8 GB |
| The same, given names to expect | 39 | 0 | silent on all 5 | 1.14 s | 1.64 s | about 1.8 GB |
| The same, told to expect English | 42 | 0 | words on all 5 | 1.00 s | 1.48 s | about 1.8 GB |
| Qwen3-ASR 0.6B (Q8), processor only | 41 | 0 | words on 1 | 0.78 s | 3.56 s | not measured |

- Left to itself, Qwen heard "Close YouTube" as Chinese and "Pause the video" as Portuguese. Told to expect English, it made up words when nobody was speaking.
- With the TV on, both usually hear the request but add what the TV said. That counts as wrong here. No model tested fixes it.
- Whisper was tested as it runs live, with its filter for silence and its list of names. Qwen had no such filter, which would probably help it with the silent clips.
- Not tested: real voices, the GrevDots' own microphones, the 1.7B version, or streaming.

## Doing it again

On GrevZima, with a folder holding `tts/` (the `en_GB-vctk-medium` Piper voice) and an empty `data/`, mounted at `/b`: run `make.py` with Piper on port 10299, then `quiet.py`, then `score.py wy 10300` for a Wyoming speech service, or `score.py llama <port>` for Qwen3-ASR in `llama-server` with its `--mmproj` file. Our build, `b11905`, runs it.
