# Audio service validation — 25 October 2026

Completed on the existing ZimaOS GrevMind deployment:

- Authenticated Piper API returned valid WAV and MP3; direct and Open WebUI-container network requests passed.
- Current Open WebUI audio configuration uses the private GrevMind speech API with Piper/Alan.
- Local speech recognition configured for Faster Whisper base.en. CPU int8 smoke test used two threads and transcribed the generated sample correctly: Hello, Grev. Grev Mind has a voice now. Let us get this working properly.
- First model download/load plus transcription took 32.82 seconds; this is not a warm transcription latency benchmark.
- Database backup and restore-integrity verification passed before settings changes; only GrevMind web was restarted.
- No paid service or Hugging Face token was configured. An unauthenticated Hub warning does not mean transcription failed.
- A temporary localhost-only SSH tunnel was opened for browser microphone testing at http://localhost:8888. It depends on the SSH process staying alive and is not permanent remote access.

Still required: owner-created admin account; real browser microphone permission and capture; a typed exchange followed by a voice exchange in the same conversation; persisted conversation check after restart; warm latency measurement. No end-to-end browser call or long-term memory test has passed yet. Hermes agent integration remains outstanding.
