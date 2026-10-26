# GrevMind Discord text integration

The official bot is installed in the configured guild and dedicated text channel. The baseline service connected successfully. The corrected v2 conversation update remains pending a successful installer run on ZimaOS.

## Deployment

Run `python3 tools/configure-discord.py` interactively on ZimaOS to verify and store the bot token privately under GrevMind's config directory. The script refuses noninteractive credential entry, verifies the bot identity and channel, and never prints the token. Existing credentials are not overwritten.

For a fresh installation run `sudo python3 tools/setup-discord.py`. For the existing baseline use `sudo python3 tools/update-discord-chat.py`. The updater builds and tests a candidate before replacing the Discord service, saves rollback configuration, and restores the previous service if readiness verification fails. Docker client/buildx configuration lives on the SSD because ZimaOS has a read-only root home. Copied application files explicitly permit the restricted runtime user to read them.

## Conversation update

Ordinary chat does not request model-generated routing JSON and cannot select a coding specialist. Specialist candidates are restricted by the latest request's intent; the main model chooses within that set. Previous user and assistant turns retain their roles rather than becoming one flattened user transcript. Explicit user-mention requests may ping users already mentioned in the incoming message; role and everyone mentions remain disabled. The main reply is independent of the specialist lock.

Shared channel context is bounded and stored in a separate SSD SQLite database. It does not mount or import the private web-chat owner profile or Hermes memories. V2 starts fresh active context while preserving the old database. Backups now include Discord SQLite snapshots and compose configuration, excluding transient Docker CLI build state.

## Verification and limitations

Offline checks cover guild/channel isolation, bot/webhook/DM rejection, bounded context, message sizing, banter routing, role preservation, and main replies while the specialist is occupied. The installer also probes local main-model replies without logging in to Discord or posting messages, then verifies gateway readiness and channel permissions.

Human conversation quality remains experimental. Qwen2.5 1.5B is retained for speed; existing 2B and Liquid candidates were inconsistent, and a downloaded Qwen3.5 4B candidate was not selected after CPU tests showed 7–25 second replies and inconsistent ordinary chat. Downloaded candidates are not automatically deployed. Voice calls and live-stream viewing are not implemented. Code output is a proposal; the bot has no shell, file execution, browsing or paid-provider capability.
