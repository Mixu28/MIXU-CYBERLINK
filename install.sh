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

if [ "${1:-}" = "--install" ] && [ -t 0 ]; then

    if [ -z "$MIXU_LANGUAGE_PRESET" ]; then
        installer_select_language
    fi

fi


mixu_install_widget() {

    if bash "$MIXU_BASE/installer/install-widget.sh" --install; then

        installer_text \
            "CYBERLINK-Einrichtung abgeschlossen." \
            "CYBERLINK setup completed." \
            "Konfiguracja CYBERLINK zakończona."

    else

        installer_text \
            "Widget-Einrichtung fehlgeschlagen." \
            "Widget setup failed." \
            "Konfiguracja widżetu nie powiodła się."

        return 1

    fi

}

set -euo pipefail

BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

APP_DIR="/opt/mixu-cyberlink"
ENGINE_DIR="/usr/local/lib/mixu-cyberlink/root_engine"
CONFIG_DIR="/etc/mixu-wifi-v3"

MODE="${1:---check}"

case "$MODE" in
    --check|--install)
        ;;
    *)
        echo "Usage: $0 [--check|--install]"
        exit 1
        ;;
esac

if [ "$(id -u)" -eq 0 ]; then
    echo "[ERROR] Start installer as normal user"
    exit 1
fi

echo "========================================"
echo " MIXU CYBERLINK PROFESSIONAL"
echo " UNIVERSAL LINUX INSTALLER"
echo "========================================"

echo "Version: $(cat "$BASE/VERSION")"
echo "Mode: $MODE"

for item in \
    main.py \
    VERSION \
    CHANGELOG.md \
    core \
    gui \
    modules \
    locales \
    assets \
    desktop \
    staging/root_integration \
    staging/deployment/mixu-wifi-v3-control
do
    if [ ! -e "$BASE/$item" ]; then
        echo "[ERROR] Missing source: $item"
        exit 1
    fi

    echo "[PASS] Source: $item"
done

if [ "$MODE" = "--check" ]; then
    "$BASE/installer/check-system.sh"

    echo
    echo "Application: $APP_DIR"
    echo "Root engine: $ENGINE_DIR"
    echo "Configuration: $CONFIG_DIR"

    echo "[PASS] Installer preflight"
    echo "[INFO] No system changes performed"
    exit 0
fi


MANIFEST="/var/lib/mixu-cyberlink/installed.sha256"
DEPLOY="/var/lib/mixu-cyberlink-deployment"

if [ -f "$MANIFEST" ]; then
    installer_text \
        "CYBERLINK ist bereits installiert." \
        "CYBERLINK is already installed." \
        "CYBERLINK jest już zainstalowany."

    echo "Version: $(cat /opt/mixu-cyberlink/VERSION)"

    mixu_install_widget

    exit 0
fi

"$BASE/installer/install-dependencies.sh" --install

echo
installer_text \
    "Lokal erstelltes CYBERLINK-Paket installieren?" \
    "Install locally built CYBERLINK package?" \
    "Zainstalować lokalnie utworzony pakiet CYBERLINK?"
installer_text \
    "Identische vorhandene Komponenten werden übernommen." \
    "Existing identical components will be adopted." \
    "Identyczne istniejące komponenty zostaną zachowane."
installer_text \
    "Benutzereinstellungen und USB-Freigaben bleiben erhalten." \
    "User settings and USB approvals will be preserved." \
    "Ustawienia użytkownika i autoryzacje USB zostaną zachowane."

installer_text \
    "Fortfahren? [j/N]" \
    "Continue? [y/N]" \
    "Kontynuować? [t/N]"

read -r answer || answer=""

case "$answer" in
    y|Y|yes|YES|j|J|ja|JA|t|T|tak|TAK) ;;
    *) echo "[INFO] Cancelled"; exit 1 ;;
esac

BUILD_OUTPUT="$(python3 "$BASE/installer/build-package.py")"
printf '%s\n' "$BUILD_OUTPUT"

PACKAGE="$(printf '%s\n' "$BUILD_OUTPUT" | sed -n 's/^Package: //p')"

test -n "$PACKAGE"

python3 "$BASE/installer/verify-package.py" "$PACKAGE"

sudo -v

if ! sudo test -e "$DEPLOY"; then
    sudo mkdir -m 700 "$DEPLOY"
fi

sudo test ! -L "$DEPLOY"
test "$(sudo stat -c '%u:%a' "$DEPLOY")" = "0:700"

ENGINE="$DEPLOY/system-deployment.py"

BUNDLE_OUTPUT="$(python3 "$BASE/installer/build-deployment-bundle.py")"

printf '%s\n' "$BUNDLE_OUTPUT"

BUNDLE="$(printf '%s\n' "$BUNDLE_OUTPUT" | sed -n 's/^Bundle: //p')"

test -n "$BUNDLE"
test -d "$BUNDLE"

(
    cd "$BUNDLE"
    sha256sum --strict -c SHA256SUMS.txt
)

MODULES=(
    system-deployment.py
    root_update_guard.py
    root_transaction.py
    file_transaction.py
    update_security.py
    update_transfer.py
)

# Refuse conflicts with existing privileged modules.

for module in "${MODULES[@]}"
do
    test -f "$BUNDLE/$module"
    test ! -L "$BUNDLE/$module"

    if sudo test -e "$DEPLOY/$module" || sudo test -L "$DEPLOY/$module"; then

        sudo test ! -L "$DEPLOY/$module"

        test "$(sudo stat -c '%u:%a' "$DEPLOY/$module")" = "0:600"

        sudo cmp "$BUNDLE/$module" "$DEPLOY/$module"
    fi
done

# Install missing modules only.

for module in "${MODULES[@]}"
do
    if ! sudo test -e "$DEPLOY/$module"; then

        sudo install -o root -g root -m 600 \
            "$BUNDLE/$module" "$DEPLOY/$module"
    fi

    test "$(sudo stat -c '%u:%a' "$DEPLOY/$module")" = "0:600"

    echo "[PASS] Deployment module: $module"
done

STAGE="$(sudo mktemp -d /var/lib/mixu-deploy-XXXXXX)"

cleanup() {
    if [[ "$STAGE" == /var/lib/mixu-deploy-* ]]; then
        sudo rm -rf -- "$STAGE"
    fi
}

trap cleanup EXIT

sudo cp -R --no-preserve=ownership \
    "$PACKAGE" "$STAGE/package"

sudo chown -R root:root "$STAGE"
sudo find "$STAGE" -type d -exec chmod 700 {} +

sudo install -o root -g root -m 600 \
    "$BASE/installer/verify-package.py" \
    "$STAGE/verify-package.py"

sudo /usr/bin/python3 -I \
    "$STAGE/verify-package.py" "$STAGE/package"

sudo install -o root -g root -m 644 \
    "$BASE/security/release-public.pem" \
    "$STAGE/release-public.pem"

sudo /usr/bin/python3 -I \
    "$ENGINE" install "$STAGE/package" --adopt-existing

installer_text \
    "[PASS] CYBERLINK-Installation abgeschlossen." \
    "[PASS] CYBERLINK installation completed." \
    "[PASS] Instalacja CYBERLINK zakończona."

mixu_install_widget
