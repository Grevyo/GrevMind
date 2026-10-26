# Full-dialogue conversation evaluation

The deployed Qwen2.5 3B GPU model passed short identity and missing-fact probes but failed real multi-turn group conversation. A full replay reproduced unwanted profanity refusals, unsolicited de-escalation, invented context and poor recovery after corrections. Short-probe success was insufficient evidence of production conversational quality.

`tools/replay-discord-dialogue.py` replays sequential user turns while feeding each generated assistant reply into subsequent context. It also tests recovery from seeded incorrect context and an explicit topic change. Input fixtures stay privately under GrevMind/config and are not committed. Reports remain private on the SSD; this is not a Discord login or message-posting test.

`sudo python3 tools/test-conversation-lab.py` prepares a temporary CPU-only Ollama service from the already-installed immutable runtime image. It compares the resident Qwen baseline and Dolphin 3 8B using the same staged persona. The lab is limited to three CPU cores and 8 GiB RAM, binds only loopback port 18883, downloads about 4.9 GB into GrevMind/chat-lab/models and stops in a finally block. Existing Discord configuration and containers are not reconfigured. Downloaded model files remain for inspection/reuse.

Dolphin is an unproven candidate, not a selected replacement. Its system-prompt steerability is described by its publisher, not established here. CPU latency must be measured. Review generated turns for actual replies, speaker tracking, corrections, harmless group banter, truthful capability claims and handling of new topics. There is no automatic humour PASS. No model is deployed by this test.

Sources: https://ollama.com/library/dolphin3 and https://huggingface.co/dphn/Dolphin3.0-Llama3.1-8B .
