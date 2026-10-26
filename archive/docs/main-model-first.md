# Main-model-first flow — 26 October 2026

This replaces the original canned acknowledgement and worker-first queue design.

Every normal conversation first calls Qwen2.5 1.5B with GrevMind's persona, compact saved profile and recent conversation. It generates a brief personal reply plus a constrained route decision. Simple conversation ends with that reply; specialist work follows only when needed. Coding and explicit memory intent are preserved. Exact selected-model labels remain visible.

The main reply is outside the specialist lock, so a queued worker does not block this stage. Fixture tests hold the worker lock and verify that the main reply still reaches the stream before releasing the specialist. Actual model tests returned conversational replies to hello and a model-switch check; the calculator example produced a brief first-response/coding decision after adding bounded reply generation. A first reply still requires actual model generation and may take seconds.

Live task records showed WebUI housekeeping templates, carried as user-role messages, entering coding/reasoning queues. These now take a separate short fast-model path that honors task formatting and skips conversational handoffs. Older assistant text containing a task marker does not misclassify a new ordinary message.

The deployment helper enables a maximum of two loaded models and warms the main and coding models with their intended contexts. It requires both to remain GPU-backed and rolls back the Compose change if this capacity test fails. Existing other apps remain untouched. Model switching, physical GPU contention and first-load overhead still exist. No permanent latency guarantee or browser-level verification is claimed before deployment.

Run enable-main-first.py with sudo while GrevMind has no active requests. It backs up data, verifies two-model residency, applies router-only streaming parameters and restarts the GrevMind router/web services. The original chat models remain available. Cloud and execution capabilities remain disabled.
