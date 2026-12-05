# Profile recall repair — 25 October 2026

A real cross-chat age test exposed two issues after initial agent connection: the original disclosure had no successful memory write, and after writing it the model sometimes ignored the injected profile and claimed it had no access to previous conversations. The earlier hardware persistence check did not establish reliable automatic capture of all new facts.

Recovered the unambiguous age statement from the local owner's staging-agent history without printing its personal value, stored it through the memory tool with the date stated, and verified it reached the system prompt of a new session. No date of birth was inferred. Private memory values were not committed to GitHub.

Updated identity instructions to use saved profile entries when answering recall questions, date age statements, respect no-save requests, require tool success before claiming saved, and avoid dismissive missing-memory replies.

Two independent fresh sessions, with ordinary user questions and no additional test system message, matched the saved age: How old am I? and Do you remember my age? The repaired profile and instructions were backed up.

This verifies the reported case, not general deterministic memory capture. Application-level memory-write verification and retrieval validation remain necessary before claiming dependable capture of all profile facts. The small local model can still omit tool calls or make false success claims; identity guidance is not a guarantee. Multi-user profile isolation remains a release prerequisite.
