#!/usr/bin/env bash

set -euo pipefail

BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

source "$BASE/installer/language.sh"

installer_language "${MIXU_INSTALL_LANG:-${LANG:-en}}"

WIDGET_ID="org.mixu.cyberlink"

WIDGET_SOURCE="$BASE/desktop/kde/$WIDGET_ID"

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"

WIDGET_TARGET="$DATA_HOME/plasma/plasmoids/$WIDGET_ID"

DESKTOP_TARGET="$DATA_HOME/applications/$WIDGET_ID.desktop"

if [ "$(id -u)" -eq 0 ]; then
    echo "[ERROR] Run as normal user"
    exit 1
fi

if ! command -v kpackagetool6 >/dev/null 2>&1; then

    installer_text \
        "KDE Plasma 6 nicht verfügbar – Widget übersprungen." \
        "KDE Plasma 6 unavailable – widget skipped." \
        "Brak KDE Plasma 6 – pominięto widżet."

    exit 0
fi

case "${1:---check}" in

    --check)

        test -f "$WIDGET_SOURCE/metadata.json"
        test -f "$WIDGET_SOURCE/contents/ui/main.qml"

        echo "[PASS] Widget source"

        if [ -d "$WIDGET_TARGET" ]; then
            echo "[PASS] Widget already installed"
        else
            echo "[INFO] Widget ready for installation"
        fi

        if [ -f "$DESKTOP_TARGET" ]; then
            echo "[PASS] Desktop entry exists"
        fi

        echo "[INFO] No changes performed"
        ;;

    --install)

        test -f "$WIDGET_SOURCE/metadata.json"
        test -f "$WIDGET_SOURCE/contents/ui/main.qml"
        test -x /usr/local/bin/mixu-cyberlink
        test -f /opt/mixu-cyberlink/assets/icons/master_original.png

        if [ -L "$WIDGET_TARGET" ]; then
            echo "[ERROR] Symbolic widget target rejected"
            exit 1
        fi

        if [ -d "$WIDGET_TARGET" ]; then

            if diff -qr "$WIDGET_SOURCE" "$WIDGET_TARGET" >/dev/null; then
                echo "[PASS] Existing widget unchanged"
            else
                kpackagetool6 \
                    --type Plasma/Applet \
                    --upgrade "$WIDGET_SOURCE"
            fi

        else

            kpackagetool6 \
                --type Plasma/Applet \
                --install "$WIDGET_SOURCE"

        fi

        mkdir -p "$DATA_HOME/applications"

        if [ -L "$DESKTOP_TARGET" ]; then
            echo "[ERROR] Symbolic desktop target rejected"
            exit 1
        fi

        if [ ! -e "$DESKTOP_TARGET" ]; then

            cat > "$DESKTOP_TARGET" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=MIXU CYBERLINK PROFESSIONAL
Comment=Wireless Control Center
Exec=/usr/local/bin/mixu-cyberlink
Path=/opt/mixu-cyberlink
Icon=/opt/mixu-cyberlink/assets/icons/master_original.png
Terminal=false
Categories=Network;Utility;
DESKTOP

            chmod 644 "$DESKTOP_TARGET"

        fi

        echo "[PASS] KDE widget installed"
        echo "[PASS] Desktop entry available"
        ;;

    --uninstall)

        if [ -d "$WIDGET_TARGET" ]; then

            kpackagetool6 \
                --type Plasma/Applet \
                --remove "$WIDGET_ID"

        fi

        installer_text \
            "Widget entfernt. Persönliche Einstellungen bleiben erhalten." \
            "Widget removed. Personal settings preserved." \
            "Widżet usunięty. Ustawienia osobiste zachowane."
        ;;

    *)

        echo "Usage: $0 --check | --install | --uninstall"
        exit 1
        ;;
esac
