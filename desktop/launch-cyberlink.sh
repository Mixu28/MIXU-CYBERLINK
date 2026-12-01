#!/bin/bash

set -eu
umask 077

script_path="$(readlink -f -- "${BASH_SOURCE[0]}")"
app_root="$(dirname "$(dirname "$script_path")")"

cd "$app_root"

lockdir="${XDG_RUNTIME_DIR:-$HOME/.cache}/mixu-cyberlink"

mkdir -p "$lockdir"

exec flock -n -E 0 \
    "$lockdir/application.lock" \
    /usr/bin/python3 "$app_root/main.py"
