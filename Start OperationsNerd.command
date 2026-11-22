#!/bin/sh
# Experimental Finder entry point. Actual Finder/macOS launch is not yet tested.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec /bin/sh "$ROOT/start.sh" "$@"
