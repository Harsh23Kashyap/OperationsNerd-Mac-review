#!/bin/sh
# Local practice starter for macOS and Linux. No Git or system Python required.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
case "$(uname -s)" in Darwin|Linux) ;; *) printf '%s\n' 'STOP: This starter supports macOS/Linux. Windows is not yet tested.' >&2; exit 2 ;; esac
if [ -t 1 ] && [ "${NO_COLOR:-}" = '' ]; then GREEN=$(printf '\033[32m'); RED=$(printf '\033[31m'); RESET=$(printf '\033[0m'); else GREEN=''; RED=''; RESET=''; fi
say() { printf '%s%s%s\n' "$GREEN" "$1" "$RESET"; }
stop() { printf '%sSTOP: %s%s\n' "$RED" "$1" "$RESET" >&2; exit 1; }
# Keep downloads and generated state private without changing the user's shell settings.
umask 077
UV=$(command -v uv || true)
if [ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ]; then UV="$HOME/.local/bin/uv"; fi
if [ -z "$UV" ]; then
    say 'STEP 1: Preparing the Python helper. This needs an internet connection.'
    tmp=$(mktemp) || stop 'Could not create a temporary download file.'
    trap 'rm -f "$tmp"' EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    if command -v curl >/dev/null 2>&1; then
        curl -fLsS --connect-timeout 15 --max-time 120 https://astral.sh/uv/install.sh -o "$tmp" || stop 'Could not download the official Python helper. Check your internet connection and try again.'
    elif command -v wget >/dev/null 2>&1; then
        wget -q --timeout=120 https://astral.sh/uv/install.sh -O "$tmp" || stop 'Could not download the official Python helper. Check your internet connection and try again.'
    else
        stop 'A download tool (curl or wget) is missing. No app data was changed.'
    fi
    UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh "$tmp" || stop 'The Python helper could not be installed. No existing app records were deleted.'
    UV="$HOME/.local/bin/uv"
    [ -x "$UV" ] || stop 'The Python helper was not found after installation.'
    rm -f "$tmp"
    trap - EXIT HUP INT TERM
fi
unset PYTHONPATH PYTHONHOME
say 'STEP 2: Opening the OperationsNerd practice starter.'
exec "$UV" run --no-project --python 3.12 "$ROOT/setup_and_run.py" --uv "$UV" "$@"
