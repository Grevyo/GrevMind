# Agent memory validation — 25 October 2026

Staging model: qwen3.5:2b-q4_K_M with an actual 65,536-token context. GPU preflight recorded 2,436,513,135 bytes in VRAM, equal to reported model bytes; the simple native test took 3.24 seconds. Original fast chat model remains separate.

The earlier temporary-marker test did not write memory. A subsequent ordinary durable-preference request also produced an acknowledgement without a tool call. More explicit testing recorded invalid replace operations before a working add. These failures were not treated as successful storage.

A native tool-schema test and an OpenAI-compatible test using reasoning_effort=none produced correctly structured add calls. The staged Hermes profile now uses agent.reasoning_effort=none, agent.tool_use_enforcement=true and explicit identity-file guidance: new facts use add; acknowledgement alone does not save data; only claim saved after a successful tool result. This is behavioural guidance, not an application-level guarantee against false claims.

Verified through live Hermes API, with actual successful memory tool results and on-disk memories/USER.md:
- British English preference.
- Ordinary user request to challenge bad ideas and admit uncertainty.
- Ordinary user request to remember the confirmed Quadro P2000 / 5 GB hardware fact.

Backups now include individually consistent snapshots of state.db, response_store.db and kanban.db plus curated memory and identity/config files. Live backup and restored integrity checks passed for all three databases. These are not one atomic cross-service snapshot.

finish-agent.py requires prior proof of a successful hardware-memory write, restarts the private agent, tests fresh-session hardware recall and runs installed Open WebUI access enforcement for all existing accounts before adding the provider. It has been uploaded and syntax checked, but its restart/access/connection tests have not yet run. No agent connection is claimed complete until those pass. Only memory is enabled; shell, coding autonomy, web browsing and multi-user agent profiles remain outstanding.
