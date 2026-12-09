#!/usr/bin/env bash
# Desinstala JUMP-CYBERSUTRO. Tus datos (atletas y saltos) se conservan salvo que pases --purge.
set -euo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/jump-cybersutro/app"
rm -f "$HOME/.local/bin/jump-cybersutro" "$HOME/.local/bin/JUMP-CYBERSUTRO"
rm -f "$DATA/applications/cl.cybersutro.JumpCybersutro.desktop" "$DATA/icons/hicolor/scalable/apps/cl.cybersutro.JumpCybersutro.svg"
if [[ "${1:-}" == "--purge" ]]; then
    rm -rf "$DATA/jump-cybersutro"
    echo "JUMP-CYBERSUTRO desinstalado, datos borrados."
else
    echo "JUMP-CYBERSUTRO desinstalado. Tus datos siguen en $DATA/jump-cybersutro (borra con --purge)."
fi
