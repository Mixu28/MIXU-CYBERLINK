#!/bin/bash

set -euo pipefail

BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

case "${1:---check}" in
    --check)
        MODE="check"
        ;;
    --install)
        MODE="install"
        ;;
    *)
        echo "Usage: $0 [--check|--install]"
        exit 1
        ;;
esac

missing=()

while IFS= read -r package
do
    [ -n "$package" ] || continue

    status="$(dpkg-query -W -f='${Status}' \
        "$package" 2>/dev/null || true)"

    if [ "$status" = "install ok installed" ]; then
        echo "[PASS] $package"
    else
        missing+=("$package")
        echo "[MISSING] $package"
    fi

done < "$BASE/packages-required.txt"

if [ "${#missing[@]}" -eq 0 ]; then
    echo "[PASS] All required dependencies installed"
    exit 0
fi

echo
echo "Missing packages: ${missing[*]}"

if [ "$MODE" = "check" ]; then
    echo "[INFO] Check mode - no changes"
    exit 2
fi

read -r -p "Install missing packages? [y/N]: " answer

case "$answer" in
    y|Y|yes|YES)
        ;;
    *)
        echo "[INFO] Installation cancelled"
        exit 1
        ;;
esac

sudo apt-get update
sudo apt-get install --no-upgrade -- "${missing[@]}"

"$BASE/check-system.sh"

echo "[PASS] Dependency installation completed"
