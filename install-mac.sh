#!/bin/bash
# Instalador de CYBER-JUMP para macOS 11 o posterior (Apple Silicon e Intel).
# Licencia GPL-3.0-or-later.
#
#   curl -fsSL https://raw.githubusercontent.com/cybersutro/jump-cybersutro/main/install-mac.sh | bash
#
# Descarga la última versión desde GitHub Releases, la copia a Aplicaciones y la abre.
# No pide contraseña ni instala nada más. Para actualizar, vuelve a ejecutarlo: tus datos
# (~/Library/Application Support/CYBER-JUMP) se mantienen.
set -euo pipefail

REPO="${CYBER_JUMP_REPO:-https://github.com/CyberSutro/jump-cybersutro}"
DMG_URL="${CYBER_JUMP_DMG_URL:-$REPO/releases/latest/download/CYBER-JUMP-macOS.dmg}"
APP="CYBER-JUMP.app"

c() { printf '\033[1;36m%s\033[0m\n' "$*"; }
ok() { printf '\033[1;32m✓ %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

c "CYBER-JUMP · instalación para Mac"
[[ "$(uname -s)" == "Darwin" ]] || die "Este instalador es para macOS. En Linux usa install.sh."
major="$(sw_vers -productVersion | cut -d. -f1)"
(( major >= 11 )) || die "Se necesita macOS 11 (Big Sur) o posterior; este Mac tiene $(sw_vers -productVersion)."

TMP="$(mktemp -d)"
MNT="$TMP/volumen"
cleanup() {
    [[ -d "$MNT" ]] && hdiutil detach -quiet "$MNT" 2>/dev/null || true
    rm -rf "$TMP"
}
trap cleanup EXIT

# 1. Descarga (o una imagen local, para las pruebas: CYBER_JUMP_DMG=/ruta/al.dmg)
if [[ -n "${CYBER_JUMP_DMG:-}" ]]; then
    cp "$CYBER_JUMP_DMG" "$TMP/app.dmg"
else
    c "Descargando la última versión..."
    curl -fL --progress-bar -o "$TMP/app.dmg" "$DMG_URL" || die "No se pudo descargar $DMG_URL"
fi

# 2. Abrir la imagen y copiar la app
mkdir -p "$MNT"
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$MNT" "$TMP/app.dmg" || die "La descarga está dañada; vuelve a intentarlo."
[[ -d "$MNT/$APP" ]] || die "La imagen no contiene $APP"

if [[ -w /Applications ]]; then
    DEST="/Applications"
else
    DEST="$HOME/Applications"          # usuario sin permisos de administrador
    mkdir -p "$DEST"
fi

# Versiones anteriores se llamaban JUMP-CYBERSUTRO: se cierran y se reemplazan por CYBER-JUMP.
# Sus datos los traslada la app sola a la carpeta nueva al abrirse.
for name in CYBER-JUMP JUMP-CYBERSUTRO; do
    if pgrep -x "$name" >/dev/null 2>&1; then
        c "Cerrando la versión abierta..."
        osascript -e "quit app \"$name\"" >/dev/null 2>&1 || true
        sleep 2
    fi
done
rm -rf "${DEST:?}/$APP" "${DEST:?}/JUMP-CYBERSUTRO.app"
ditto "$MNT/$APP" "$DEST/$APP"
# Descargada con curl no lleva la marca de cuarentena; por si acaso se quita (solo de esta app)
xattr -dr com.apple.quarantine "$DEST/$APP" 2>/dev/null || true
ok "Instalada en $DEST/$APP"

if [[ -z "${CYBER_JUMP_NO_OPEN:-}" ]]; then
    open "$DEST/$APP"
    ok "Listo. La encuentras en Aplicaciones y en Launchpad como CYBER-JUMP."
fi
