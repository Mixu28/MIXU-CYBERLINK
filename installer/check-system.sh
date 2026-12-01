#!/bin/bash

set -eu

BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if [ ! -r /etc/os-release ]; then
    echo "[ERROR] Linux distribution unknown"
    exit 1
fi

. /etc/os-release

echo "========================================"
echo " MIXU CYBERLINK - SYSTEM CHECK"
echo "========================================"

echo "Distribution: ${PRETTY_NAME:-Unknown}"
echo "Architecture: $(uname -m)"
echo "Kernel: $(uname -r)"

if ! command -v apt-get >/dev/null 2>&1 ||
   ! command -v dpkg-query >/dev/null 2>&1
then
    echo "[ERROR] Debian-compatible package manager required"
    exit 1
fi

case "$(dpkg --print-architecture)" in
    amd64|arm64)
        echo "[PASS] Supported target architecture"
        ;;
    *)
        echo "[ERROR] Unsupported architecture"
        exit 1
        ;;
esac

missing=0

echo
echo "=== REQUIRED PACKAGES ==="

while IFS= read -r package
do
    [ -n "$package" ] || continue

    status="$(dpkg-query -W -f='${Status}' \
        "$package" 2>/dev/null || true)"

    if [ "$status" = "install ok installed" ]; then
        echo "[PASS] $package"
    else
        echo "[MISSING] $package"
        missing=$((missing + 1))
    fi
done < "$BASE/packages-required.txt"

echo
echo "=== OPTIONAL PACKAGES ==="

while IFS= read -r package
do
    [ -n "$package" ] || continue

    status="$(dpkg-query -W -f='${Status}' \
        "$package" 2>/dev/null || true)"

    if [ "$status" = "install ok installed" ]; then
        echo "[PASS] $package"
    else
        echo "[OPTIONAL] $package"
    fi
done < "$BASE/packages-optional.txt"

echo
echo "Missing required packages: $missing"

if [ "$missing" -eq 0 ]; then
    echo "[PASS] SYSTEM REQUIREMENTS"
else
    echo "[INFO] Dependencies required"
    exit 2
fi
