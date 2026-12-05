# GrevMind speech measurements

Measured 27 October 2026. Inference ran locally on the Zima. No Discord call has been tested yet.

## Transcription

| Model | Device / threads | Median seconds | Range | Normalised word errors | Peak process RAM |
|---|---|---:|---:|---:|---:|
| base.en | cpu / 2 | 0.796 | 0.737–0.828 | 0/78 | 0.41 GiB |
| small.en | cpu / 2 | 2.308 | 2.205–2.421 | 0/78 | 1.11 GiB |
| medium.en | cpu / 2 | 6.940 | 6.712–7.366 | 0/78 | 3.85 GiB |
| distil-large-v3 | cpu / 2 | 11.088 | 11.036–11.189 | 0/78 | 4.12 GiB |

Nine studio recordings repeat three sentences across English, Scottish and Welsh speakers. Zero errors here does not establish accuracy on spontaneous or noisy Discord speech. Case and punctuation are excluded from word-error counts. Process peaks include the failed GPU probe where applicable.

The packaged CTranslate2 CUDA kernels failed on the K2200 with cudaErrorNoKernelImageForDevice. The already-installed Base English cache met the approximately one-second target on CPU, with no further model download.

## Speech output

| Engine / voice | Generation | Output duration | Device |
|---|---:|---:|---|
| Kokoro / bm_george | 3.607 s | 7.829 s | CPU, two threads |
| Kokoro / bm_lewis | 3.632 s | 7.787 s | CPU, two threads |
| Kokoro / bf_emma | 3.206 s | 6.763 s | CPU, two threads |
| F5 v1 Base / public English reference | 370.654 s | 9.344 s | CPU, two threads, 32 steps |

Lewis was chosen by the owner. F5 on this tested CPU configuration is unsuitable for live conversation. This does not measure F5 on a compatible GPU.

Actual loopback HTTP probe: rejected missing authentication, transcribed public speech in about 0.8–0.9 s, generated the first Lewis sentence in about 0.76–0.86 s, produced valid MP3 and Discord PCM, and successfully used the existing Piper service when a Kokoro failure was deliberately injected. These are component measurements, not end-to-end voice-call latency.

## Attribution

Yamagishi, Veaux and MacDonald (2019), CSTR VCTK Corpus 0.92, University of Edinburgh, doi:10.7488/ds/2645. Public studio benchmark recordings, CC BY 4.0. F5 uses the public p225 reference; it is not the owner or Lewis.

[VCTK source](https://datashare.ed.ac.uk/handle/10283/3443) · [Kokoro runtime](https://github.com/thewh1teagle/kokoro-onnx) · [F5 source](https://github.com/SWivid/F5-TTS)
## Deployment choice and limits

The optional voice profile selects cached base.en CPU int8/two threads and Kokoro Lewis. It pins Faster Whisper 1.2.1, CTranslate2 4.6.2, PyAV 16.1.0, Kokoro ONNX 0.5.0 and ONNX Runtime 1.31.1. The incompatible latest PyAV release was replaced after a real decoder failure. The standard speech image has no NVIDIA libraries; GPU probe dependencies are separate. It reads only cached weights, including the existing base.en snapshot.

The voice adapter locks discord.js 14.27.0, @discordjs/voice 0.19.2, native Opus 0.10.0 and DAVE. Official bot receive/send must still be verified in a live call. The received-VAD-end to player-start metric is not an external mouth-to-ear measurement.

Sequential STT, approximately 3.3 s model first content, sentence completion and synthesis are unlikely to meet the original 2.5 s voice target. Actual call latency remains unmeasured; no faster claim is made.
