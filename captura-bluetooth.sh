#!/bin/bash
# JUMP-CYBERSUTRO · Captura Bluetooth para Mac y Linux. Licencia GPL-3.0-or-later.
#
#   curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/captura-bluetooth.sh | bash
#
# Descarga el programa de captura (un solo archivo, sin instalar nada) desde GitHub Releases
# y lo abre. Al terminar deja la captura en tu Escritorio. Las opciones van después de «bash -s --»,
# por ejemplo:  ... | bash -s -- --buscar
set -euo pipefail

REPO="${JUMP_CYBERSUTRO_REPO:-https://github.com/CyberSutro/jump-cybersutro}"
c() { printf '\033[1;36m%s\033[0m\n' "$*"; }
die() { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

case "$(uname -s)" in
    Darwin) ASSET="JUMP-CYBERSUTRO-CapturaBluetooth-macOS" ;;
    Linux)
        [[ "$(uname -m)" == "x86_64" ]] || die "El programa armado es para Linux de 64 bits (x86_64). En otros equipos: python3 -m pip install bleak y ejecuta tools/captura_bluetooth.py"
        ASSET="JUMP-CYBERSUTRO-CapturaBluetooth-Linux" ;;
    *) die "Este script es para Mac y Linux. En Windows descarga JUMP-CYBERSUTRO-CapturaBluetooth.exe" ;;
esac

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
BIN="$TMP/captura-bluetooth"

if [[ -n "${JUMP_CYBERSUTRO_CAPTURA:-}" ]]; then   # para las pruebas: un programa local
    cp "$JUMP_CYBERSUTRO_CAPTURA" "$BIN"
else
    c "Descargando el programa de captura..."
    curl -fL --progress-bar -o "$BIN" "$REPO/releases/latest/download/$ASSET" \
        || die "No se pudo descargar $ASSET"
fi
chmod +x "$BIN"
[[ "$(uname -s)" == "Darwin" ]] && xattr -c "$BIN" 2>/dev/null || true

# Con «curl ... | bash» la entrada es el propio script: el programa lee el teclado desde la terminal
if [[ -t 0 ]] || ! { : </dev/tty; } 2>/dev/null; then
    "$BIN" "$@"
else
    "$BIN" "$@" </dev/tty
fi
