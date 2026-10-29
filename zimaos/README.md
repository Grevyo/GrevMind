# GrevMind as a ZimaOS app

The dashboard is a normal ZimaOS app, laid out like Grev-NetWatch:

- App folder: `/DATA/AppData/GrevMind-Dashboard` (compose file + `dashboard/` code)
- ZimaOS registration: `casaos-cli app-management install -f /DATA/AppData/GrevMind-Dashboard/docker-compose.yml`
- Login key: `/media/SSD-SanDisk/GrevMind/config/dashboard.key`

To update the code: copy `dashboard/` into the app folder, then
`casaos-cli app-management restart grevmind-dashboard`.

Pages: `/chat` (private chat, the page you land on after signing in), `/code` (the agent team), `/` (status), `/rate` (blind chat test).
Chats are stored in `/media/SSD-SanDisk/GrevMind/dashboard-data/chats.sqlite`. The chat reaches the core with the web
adapter key copied into `config/dashboard-chat.json` (mode 600); if `WEB_API_KEY` is rotated, regenerate that file.

It runs from the Python image already on the Zima, reads GrevMind's request logs read-only and only
sees the GPUs through nvidia-smi. The core GrevMind services stay managed by tools/apply_takeover.sh,
which has backup/test/rollback steps the ZimaOS installer can't do.

## Code side (workbench)

The same app runs a second container, `grevmind-workbench`, where Codex (your ChatGPT Plus plan), Claude Code
(your Claude Pro plan) and the local coder take turns on projects. Discord never touches it, and it is the only
part of GrevMind that uses cloud AI.

- Projects: `/media/SSD-SanDisk/GrevMind/workspaces/<project>`, each a git repo. The chats live in `workspaces/.grevmind/`.
  Archived projects go to `workspaces/.archive/`.
- Every project has `.grevmind/brief.md` (you write it) and `.grevmind/handoff.md` (the agents keep it current).
  Both stay out of the project's git history.
- After every turn GrevMind commits the changes as a checkpoint. Undo adds a commit that reverses it.
- Tools: Node and the agent CLIs are pinned in `tools/install_workbench.sh` and live in `runtime/node-*` and `workbench/tools`.
  To upgrade, change the versions there and rerun it.
- Sign-ins live in `workbench/home`. Sign in once yourself:
  `sh /media/SSD-SanDisk/GrevMind/code/rework/tools/workbench_login.sh codex` (then `claude`, or `status`).
- The container sees only the workspaces, that home and the tools. It runs as GrevZima with no extra privileges,
  so agents run commands there without asking.
- The dashboard reaches the workbench with `config/workbench.token` (mode 600).
