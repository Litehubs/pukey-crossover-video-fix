export PUKEY_FIX_WHISKY=1
#!/usr/bin/env bash
exec "$(cd "$(dirname "$0")" && pwd)/source/run-action.sh" install "$@"
