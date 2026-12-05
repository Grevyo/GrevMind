#!/bin/sh
# Sign the workbench's agents in to your own subscriptions. Run it yourself on
# the Zima (ssh in as GrevZima); the sign-ins land in the workbench's home and
# GrevMind never sees your password.
#   sh workbench_login.sh codex    ChatGPT Plus: shows a code to enter at a link
#   sh workbench_login.sh claude   Claude Pro: shows a link, then asks for the code
#   sh workbench_login.sh status
set -eu
ROOT=/media/SSD-SanDisk/GrevMind
export HOME=$ROOT/workbench/home DISABLE_AUTOUPDATER=1
export PATH=$ROOT/workbench/tools/bin:$ROOT/runtime/node-v24.21.0/bin:$PATH
case "${1:-}" in
  codex) codex login --device-auth ;;
  claude) claude auth login --claudeai ;;
  status) codex login status || true; claude auth status || true ;;
  *) echo "usage: sh $0 codex|claude|status"; exit 2 ;;
esac
