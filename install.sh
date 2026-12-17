#!/usr/bin/env bash
# Instalador de CYBER-JUMP (Linux). Licencia GPL-3.0-or-later.
#
#   ./install.sh            instala desde esta carpeta
#   curl -fsSL <url-raw>/install.sh | bash     instala descargando desde GitHub
#
# Instala solo para tu usuario (sin tocar el sistema), salvo las dependencias
# GTK4/WebKit, que se piden al gestor de paquetes con sudo si faltan.
set -euo pipefail

REPO="${CYBER_JUMP_REPO:-https://github.com/cybersutro/jump-cybersutro}"
BRANCH="${CYBER_JUMP_BRANCH:-main}"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/cyber-jump/app"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

c() { printf '\033[1;36m%s\033[0m\n' "$*"; }
ok() { printf '\033[1;32m✓ %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m! %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

c "CYBER-JUMP · instalación"

# 1. Código fuente: esta carpeta o descarga desde GitHub
# Solo se usa una copia local si este script se ejecutó como archivo (./install.sh) dentro del
# proyecto. Con «curl ... | bash» no hay archivo: se descarga siempre desde GitHub, aunque la
# carpeta actual contenga un app.py ajeno.
SRC=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
    SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || true)"
fi
if [[ -z "$SRC" || ! -f "$SRC/app.py" || ! -f "$SRC/packaging/cyber-jump.svg" ]] \
        || ! grep -q 'APP_NAME = "CYBER-JUMP"' "$SRC/server.py" 2>/dev/null; then
    command -v curl >/dev/null || die "Necesitas curl"
    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT
    c "Descargando desde $REPO ..."
    curl -fsSL "$REPO/archive/refs/heads/$BRANCH.tar.gz" | tar -xz -C "$TMP" --strip-components=1
    SRC="$TMP"
fi

# 2. Dependencias: Python 3 + GTK4 + WebKit 6 (bindings de GObject)
have_deps() {
    python3 - <<'EOF' 2>/dev/null
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("WebKit", "6.0")
from gi.repository import Gtk, WebKit
EOF
}
if have_deps; then
    ok "Dependencias GTK4/WebKit presentes"
else
    c "Instalando dependencias (te pedirá tu contraseña)..."
    if command -v dnf >/dev/null; then
        sudo dnf install -y python3 python3-gobject gtk4 webkitgtk6.0
    elif command -v apt-get >/dev/null; then
        sudo apt-get update
        sudo apt-get install -y python3 python3-gi gir1.2-gtk-4.0 gir1.2-webkit-6.0
    elif command -v pacman >/dev/null; then
        sudo pacman -S --needed --noconfirm python python-gobject gtk4 webkitgtk-6.0
    elif command -v zypper >/dev/null; then
        sudo zypper install -y python3 python3-gobject typelib-1_0-Gtk-4_0 typelib-1_0-WebKit-6_0
    else
        die "No reconozco tu distribución. Instala a mano: Python 3, PyGObject, GTK 4 y WebKitGTK 6.0"
    fi
    have_deps || die "Las dependencias siguen faltando (se necesita WebKitGTK 6.0)"
    ok "Dependencias instaladas"
fi

# 3. Copiar la aplicación (los datos del usuario viven aparte y no se tocan)
# Versiones anteriores se llamaban JUMP-CYBERSUTRO: sus datos pasan a la carpeta nueva.
OLD="${XDG_DATA_HOME:-$HOME/.local/share}/jump-cybersutro"
NEW="$(dirname "$DEST")"
if [[ -d "$OLD" && ! -e "$NEW" ]]; then
    mv "$OLD" "$NEW"
    rm -rf "$NEW/app"
    ok "Datos trasladados a $NEW"
fi
mkdir -p "$DEST"
if [[ "$(realpath "$SRC")" != "$(realpath "$DEST")" ]]; then
    rm -rf "$DEST"
    mkdir -p "$DEST"
    cp -r "$SRC"/{app.py,server.py,db.py,mat.py,science.py,report.py,demo_seed.py,uninstall.sh,web,LICENSE,DEDICATORIA.md} "$DEST"/
    [[ -d "$SRC/docs" ]] && cp -r "$SRC/docs" "$DEST"/
fi
# Copia antigua del programa (si quedó algún dato allí, la app lo trae sola al abrirse)
rm -rf "$OLD/app"
rm -f "$HOME/.local/bin/JUMP-CYBERSUTRO"
ok "Aplicación en $DEST"

# 4. Comando 'cyber-jump' (y 'CYBER-JUMP')
mkdir -p "$BIN"
cat > "$BIN/cyber-jump" <<EOF
#!/usr/bin/env bash
exec python3 "$DEST/app.py" "\$@"
EOF
chmod +x "$BIN/cyber-jump"
ln -sf "$BIN/cyber-jump" "$BIN/CYBER-JUMP"
ln -sf "$BIN/cyber-jump" "$BIN/jump-cybersutro"   # el nombre antiguo sigue funcionando
ok "Comando: cyber-jump"

# 5. Ícono y acceso en el menú de aplicaciones
mkdir -p "$APPS" "$ICONS"
cp "$SRC/packaging/cyber-jump.svg" "$ICONS/cl.cybersutro.JumpCybersutro.svg"
cat > "$APPS/cl.cybersutro.JumpCybersutro.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=CYBER-JUMP
GenericName=Evaluación de saltos
Comment=Mide saltos con una alfombra de contacto USB
Exec=$BIN/cyber-jump
Icon=cl.cybersutro.JumpCybersutro
Terminal=false
Categories=Education;Science;Sports;
Keywords=salto;jump;cmj;sj;drop;alfombra;contact mat;
StartupWMClass=cl.cybersutro.JumpCybersutro
EOF
update-desktop-database "$APPS" >/dev/null 2>&1 || true
gtk-update-icon-cache -q "${ICONS%/scalable/apps}" >/dev/null 2>&1 || true
ok "Acceso agregado al menú de aplicaciones"

# 6. Avisos
case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "Agrega $BIN a tu PATH (o abre una terminal nueva) para usar el comando." ;;
esac
if ! ls /dev/input/by-id/*Gamepad*event* >/dev/null 2>&1; then
    warn "No veo la alfombra conectada ahora. Conéctala cuando quieras; la app la detecta sola."
fi

echo
c "Listo. Escribe:  cyber-jump        (o --demo para probar sin alfombra)"
