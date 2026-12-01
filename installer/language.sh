#!/usr/bin/env bash

installer_language() {

    case "${1:-${MIXU_INSTALL_LANG:-${LANG:-en}}}" in
        de*) INSTALL_LANG=de ;;
        pl*) INSTALL_LANG=pl ;;
        *)   INSTALL_LANG=en ;;
    esac

    export INSTALL_LANG
    export MIXU_INSTALL_LANG="$INSTALL_LANG"
}

installer_select_language() {

    printf '\n'
    printf '========================================\n'
    printf ' MIXU CYBERLINK V3.0 PROFESSIONAL\n'
    printf '========================================\n'
    printf ' [1] Deutsch\n'
    printf ' [2] English\n'
    printf ' [3] Polski\n'
    printf '\n'

    local selection

    read -r -p "Language / Sprache / Język: " selection || selection=""

    case "$selection" in
        1) installer_language de ;;
        2) installer_language en ;;
        3) installer_language pl ;;
        *) installer_language ;;
    esac
}

installer_text() {

    case "$INSTALL_LANG" in
        de) printf '%s\n' "$1" ;;
        pl) printf '%s\n' "$3" ;;
        *)  printf '%s\n' "$2" ;;
    esac
}

installer_language
