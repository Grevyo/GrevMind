# Code page compared with the Codex and Claude desktop apps

Audit of 30 October 2026. The Code page drives the same Codex and Claude Code programs headless (`codex exec --json`, `claude -p --output-format stream-json`), so the models, tools, MCP servers and project instruction files (AGENTS.md, CLAUDE.md) behave the same. The gaps are in what the page lets you see and do around them.

## Same as the apps
- Models and effort: every Codex GPT-6+ model your plan offers, Claude Opus/Sonnet/Haiku, with each model's effort levels. Older Codex models are left out on purpose.
- Sessions: each worker carries on its own session in a project while the model stays the same. Shared chat and the handoff note carry the context between workers.
- Stop: stops the worker and anything it started.
- Tool calls: commands, edits, searches and plan updates appear as steps with their output. Claude's edits now show the lines changed (fixed in this audit).
- Diffs and undo: every turn is a checkpoint, with a full diff viewer, Undo and "ask the other worker to review".
- Attachments: attach, paste or drop files and screenshots (up to 8, 20 MB each). Codex gets pictures with `--image`, Claude opens them itself, and the local coder gets `--file` (added after this audit).
- Sending while it works: type while a worker runs and the message queues on the workbench (up to 10), going as the next turn when it finishes. The queue pauses after Stop, a failure or a plan to approve. Steering mid-turn isn't possible: the CLIs take one prompt per turn (added after this audit).
- Usage: 5-hour and weekly allowance for both. Each turn now shows its tokens and how far the allowance moved (added in this audit).

## Costs the apps don't have
- Cloud mode and GrevMind routing add a picking step. Gemma picks for free; Cloud mode's Sol 6.1 picker spends Codex allowance, and big jobs add a plan writer (Sol or Opus). Both now show their tokens with the turn.
- Every turn's prompt includes GrevMind's rules, the recent shared chat and the handoff instructions. When a worker resumes its own session, only the chat since its last turn is sent.

## Gaps, smallest first
| Gap | Apps | Here | Suggested approach |
|---|---|---|---|
| Reasoning | Shown as "thinking" | Hidden | Parse Codex `reasoning` items and Claude `thinking` blocks into collapsed steps. |
| Model switch | The conversation continues | A new session starts; the shared chat is the context | Pass the old session's summary, or keep one session per worker across models where the CLI allows. |
| Live typing | Text streams word by word | Each message appears when complete | Claude: `--include-partial-messages`. Codex exec only gives complete messages. |
| New conversation | "New chat" or /clear in the same project | One chat per project; session resets only on model change | Add a "Fresh session" button that clears the worker's saved session id. |
| Approvals | Ask before commands and edits | Everything runs without asking, inside the container | By design (the container is the sandbox, checkpoints give undo). A per-project "ask first" would need the CLIs' approval prompts piped back to the page. |
| Slash commands | /compact, /review, /init and so on | Not offered | Map a few to plain prompts (review = the existing Review button). The CLIs compact long sessions on their own. |
| Context left | Shows how full the context is | Not shown | Each turn's token count is now shown. A full meter needs the model's context size from the CLI. |

## Usage panels: what was wrong
Codex only reports its allowance in its own session logs after a turn. After a quiet spell, the panel kept showing the last figure (98%) long after that 5-hour window had reset, and GrevMind treated Codex as nearly full. Windows past their reset time are now dropped, with a note that Codex reports again after its next turn. The Code page also refreshed usage only once a minute; it now refreshes as soon as a run ends.
