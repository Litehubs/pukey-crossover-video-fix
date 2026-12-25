#!/usr/bin/env bash
export PUKEY_FIX_WHISKY=1
exec "$(cd "$(dirname "$0")" && pwd)/source/run-action.sh" uninstall "$@"
