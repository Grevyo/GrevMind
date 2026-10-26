# Discord participation update

The bot previously queued a reply to every allowed human message. The staged update retains permitted channel messages as shared context but responds to direct mentions, its name, replies to its messages, and short unambiguous follow-ups. Replies aimed at another person stay silent. Open group questions are considered only when the model can add a useful local answer; negative, malformed, failed or stale decisions send nothing. Optional interjections have a 90-second cooldown. Explicit stop requests silence that person's automatic follow-ups until a direct re-address or timeout.

Context snapshots are captured when a message arrives, so the latest message is not duplicated and later messages are not substituted into an earlier request. The context window includes up to 30 recent turns with the personality builder's character budget. Public channel context remains separate from private web-chat profiles.

Offline tests cover silent observation, direct contact, peer replies, follow-up continuity, stop/re-address, fail-closed interjection decisions and specialist concurrency. These tests do not establish conversational intelligence or humour. The running model remains unchanged until the updater is applied; this update preserves the current model/provider settings when invoked without flags.

Apply with sudo python3 tools/update-discord-chat.py on ZimaOS. The updater also saves a read-only inventory of installed model mount locations and manifest names, including named volumes. It never reads environment values or token files for inventory. Model comparison helpers no longer pull missing models: they stop and require locating the installed store instead. Private dialogue fixtures and reports are not committed.
