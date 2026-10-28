# Step 1: idle sleep, verification before deployment

The idle controller is staged, not active. It owns one fixed existing llama-server command inside the model container. It never receives a Docker socket, arbitrary command or arbitrary URL. The existing pinned server binary and CUDA libraries remain the backend. A future coder instance can use the same controller with its own timer; no coder has been installed by this step.

The core requests admission before waking or tokenizing. Optional Discord checks are denied while the backend is asleep or unloading. Direct contact gets a short-lived admission, an approved random wake line before loading, then a load/restore and inference. Concurrent wake requests start one child. Idle unload is suspended while requests hold admissions; abandoned admissions expire. A direct request during cache saving cancels the unload, or waits for stop/reload if stopping has already begun. This avoids dropping requests at the native sleep transition.

On the idle deadline, save the slot to the private SSD cache and terminate the child; the wrapper stays available. Cache files are private and bound to the binary, command/configuration and model metadata. On wake, restore before permitting model calls. Missing/corrupt cache falls back to ordinary prefill and is reported. Conversation databases remain authoritative and are never deleted by sleep. The private slot cache can contain prompt data and is distinct from a conversation dataset.

The 36 wake lines were approved on 28 October 2026. Immediate repeats are excluded. Discord text sends the wake line separately and omits it from delivered conversation history. Web marks it so history preparation removes it from subsequent prompts. Voice speaks it but excludes it from saved spoken conversation. First-any-audio and first-real-answer-audio are recorded separately. Actual live voice timing remains unverified.

Verification so far: 127 Python checks and seven voice pipeline checks pass. On an isolated CPU-only synthetic probe, the controller unloaded the child after an accelerated three-second timeout, rejected optional wake checks and reused the restored cache. First content was 11.22 seconds with restoration versus 31.63 without; both include approximately 11 seconds of model loading. These are CPU measurements, not P2000 latency claims. A separate slot test reduced prompt evaluation from 328 tokens to five after restart/restore.

Run the next privileged test with:

```sh
sudo python3 /media/SSD-SanDisk/GrevMind/code/rework/tools/check_idle_gpu.py --apply
```

This is a **verification-only maintenance test**, lasting roughly 18–25 minutes. It backs up the existing databases/configuration, builds a candidate from the exact current model image and checks its controller hash. It temporarily stops only existing GrevMind inference/text/voice gateways so the P2000 can be tested in isolation. WebUI's database and container, search/research, speech and unrelated applications remain running; GrevMind replies are unavailable during the model test. Voice may require `/join` afterwards.

The candidate has no network, runs as the existing non-root UID, uses only the P2000, has a read-only model mount, a private SSD cache, and resource/log limits. Only trusted infrastructure test code runs; no model-generated program is executed. Synthetic text drives generation. The probe uses the real 900-second timer, printing progress every 30 seconds, then verifies GPU memory/power, page-cache residency, optional no-wake behaviour, actual restored prompt reuse and wake-to-first-content time. A second candidate disables restoration for the comparison. It records private reports/logs and restores the original containers, without promoting the candidate or changing the environment file. Failures retain a restoration report and are not an acceptance pass.

After reviewing actual P2000 results, install/verify the idle-enabled core/model/gateway images and live web/voice behaviour within Step 1. Wait for the user's OK before K2200 compatibility work. Cloud, training and rating-dataset collection remain off.
