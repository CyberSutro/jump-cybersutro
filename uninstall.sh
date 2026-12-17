#!/usr/bin/env bash
# Desinstala CYBER-JUMP. Tus datos (atletas y saltos) se conservan salvo que pases --purge.
set -euo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/cyber-jump/app"
rm -f "$HOME/.local/bin/cyber-jump" "$HOME/.local/bin/CYBER-JUMP" "$HOME/.local/bin/jump-cybersutro"
rm -f "$DATA/applications/cl.cybersutro.JumpCybersutro.desktop" "$DATA/icons/hicolor/scalable/apps/cl.cybersutro.JumpCybersutro.svg"
if [[ "${1:-}" == "--purge" ]]; then
    rm -rf "$DATA/cyber-jump"
    echo "CYBER-JUMP desinstalado, datos borrados."
else
    echo "CYBER-JUMP desinstalado. Tus datos siguen en $DATA/cyber-jump (borra con --purge)."
fi
