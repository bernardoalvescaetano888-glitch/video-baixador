#!/usr/bin/env bash
# Instala o Video Baixador na pasta do usuário (Linux x64 ou ARM64).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DATA_DIR="$HOME/.local/share/video-baixador"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"

if [ ! -f "$HERE/VideoBaixador" ]; then
    echo "Arquivo VideoBaixador não encontrado. Extraia o pacote completo primeiro." >&2
    exit 1
fi

install -d "$DATA_DIR" "$APP_DIR" "$ICON_DIR"
install -m 755 "$HERE/VideoBaixador" "$DATA_DIR/VideoBaixador"
install -m 644 "$HERE/icon.png" "$ICON_DIR/video-baixador.png"
sed "s|@EXEC@|$DATA_DIR/VideoBaixador|" "$HERE/video-baixador.desktop" \
    > "$APP_DIR/video-baixador.desktop"

update-desktop-database "$APP_DIR" 2>/dev/null || true
echo "Instalado! Procure por 'Video Baixador' no menu de aplicativos."
