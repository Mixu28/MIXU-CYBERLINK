#!/bin/bash

# MIXU_INSTALLER_INTEGRATED

MIXU_BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MIXU_LANGUAGE_PRESET="${MIXU_INSTALL_LANG:-}"
source "$MIXU_BASE/installer/language.sh"

if [ "$(id -u)" -eq 0 ]; then
    installer_text \
        "Bitte als normaler Benutzer starten." \
        "Please run as normal user." \
        "Uruchom jako zwykły użytkownik."
    exit 1
fi

if [ "${1:-}" = "--uninstall" ] && [ -t 0 ]; then

    if [ -z "$MIXU_LANGUAGE_PRESET" ]; then
        installer_select_language
    fi

fi


set -euo pipefail

MODE="${1:---check}"

case "$MODE" in
    --check|--uninstall)
        ;;
    *)
        echo "Usage: $0 [--check|--uninstall]"
        exit 1
        ;;
esac

echo "========================================"
echo " MIXU CYBERLINK - UNINSTALLER"
echo "========================================"

targets=(
    "/opt/mixu-cyberlink"
    "/usr/local/bin/mixu-cyberlink"
    "/usr/local/bin/mixu-cyberlink-control"
    "/usr/local/bin/mixu-wifi-v3-control"
    "/usr/local/lib/mixu-cyberlink"
    "/usr/share/applications/org.mixu.cyberlink.desktop"
)

echo "=== APPLICATION COMPONENTS ==="

for target in "${targets[@]}"
do
    if [ -e "$target" ]; then
        echo "[FOUND] $target"
    else
        echo "[NOT INSTALLED] $target"
    fi
done

echo
echo "=== PRESERVED DATA ==="

echo "$HOME/.config/mixu-cyberlink"
echo "$HOME/.local/state/mixu-cyberlink"
echo "$HOME/.local/share/mixu-cyberlink"
echo "/etc/mixu-wifi-v3"

echo
echo "[INFO] System dependencies will be preserved"

if [ "$MODE" = "--check" ]; then
    echo "[PASS] Uninstaller preflight"
    echo "[INFO] No files removed"
    exit 0
fi


MANIFEST="/var/lib/mixu-cyberlink/installed.sha256"
DEPLOY="/var/lib/mixu-cyberlink-deployment"
ENGINE="$DEPLOY/system-deployment.py"

if [ "$(id -u)" -eq 0 ]; then
    echo "[ERROR] Start as normal user"
    exit 1
fi

if [ ! -f "$MANIFEST" ]; then
    echo "[INFO] No registered installation"
    exit 0
fi

echo
installer_text \
    "Bitte CYBERLINK vor dem Fortfahren schließen." \
    "Close CYBERLINK before continuing." \
    "Zamknij CYBERLINK przed kontynuowaniem."
installer_text \
    "Programmdateien und Root-Helfer werden entfernt." \
    "Application files and root helpers will be removed." \
    "Pliki programu i komponenty root zostaną usunięte."
installer_text \
    "Einstellungen, Protokolle und Hardware-Freigaben bleiben erhalten." \
    "Settings, logs and hardware approvals will be preserved." \
    "Ustawienia, dzienniki i autoryzacje sprzętu zostaną zachowane."

installer_text \
    "CYBERLINK deinstallieren? [j/N]" \
    "Uninstall CYBERLINK? [y/N]" \
    "Odinstalować CYBERLINK? [t/N]"

read -r answer || answer=""

case "$answer" in
    y|Y|yes|YES|j|J|ja|JA|t|T|tak|TAK) ;;
    *) echo "[INFO] Cancelled"; exit 0 ;;
esac

sudo -v

sudo test ! -L "$DEPLOY"
sudo test ! -L "$ENGINE"

test "$(sudo stat -c '%u:%a' "$DEPLOY")" = "0:700"
test "$(sudo stat -c '%u:%a' "$ENGINE")" = "0:600"

sudo /usr/bin/python3 -I "$ENGINE" uninstall

installer_text \
    "[PASS] CYBERLINK-Deinstallation abgeschlossen." \
    "[PASS] CYBERLINK uninstallation completed." \
    "[PASS] Deinstalacja CYBERLINK zakończona."

installer_text \
    "Auch das KDE-CYBERLINK-Widget entfernen? [j/N]" \
    "Remove the KDE CYBERLINK widget too? [y/N]" \
    "Usunąć również widżet KDE CYBERLINK? [t/N]"

read -r widget_answer || widget_answer=""

case "$widget_answer" in

    y|Y|yes|YES|j|J|ja|JA|t|T|tak|TAK)

        bash "$MIXU_BASE/installer/install-widget.sh" --uninstall
        ;;

    *)

        installer_text \
            "Persönliches Widget bleibt erhalten." \
            "Personal widget preserved." \
            "Widżet osobisty został zachowany."
        ;;
esac
