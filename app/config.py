"""Persistencia de configuracoes do aplicativo."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

APP_NAME = "VideoBaixador"


def app_data_dir() -> Path:
    """Pasta de dados do app, por sistema operacional."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    folder = base / APP_NAME
    folder.mkdir(parents=True, exist_ok=True)
    return folder


CONFIG_PATH = app_data_dir() / "config.json"

DEFAULTS: dict[str, Any] = {
    "download_dir": str(Path.home() / "Downloads"),
    "format": "MP4",
    "mp4_quality": "Melhor disponível",
    "mp3_bitrate": "192 kbps",
}


def load() -> dict[str, Any]:
    data = dict(DEFAULTS)
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for key in DEFAULTS:
                if key in raw:
                    data[key] = raw[key]
    except (OSError, ValueError):
        pass
    return data


def save(data: dict[str, Any]) -> None:
    try:
        CONFIG_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        pass
