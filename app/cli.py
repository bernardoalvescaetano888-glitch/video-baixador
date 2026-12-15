"""Modo terminal - funciona em desktop, servidores e Android (Termux).

Exemplos:
    python -m app.cli "https://..."                 # MP4 na melhor qualidade
    python -m app.cli "https://..." -a -q 320       # MP3 320 kbps
    python -m app.cli "https://..." -q 720 -o ~/Videos
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from . import engine
from .downloader import DownloadWorker
from .utils import human_bytes, human_eta


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video-baixador",
        description="Baixa vídeos (MP4) ou áudios (MP3) a partir de um link.",
    )
    parser.add_argument("url", help="link do vídeo")
    parser.add_argument(
        "-a", "--audio", action="store_true", help="baixar apenas o áudio em MP3"
    )
    parser.add_argument(
        "-q",
        "--quality",
        default=None,
        help="MP4: altura máxima (ex.: 720). MP3: bitrate (ex.: 192).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=str(Path.home() / "Downloads"),
        help="pasta de destino (padrão: ~/Downloads)",
    )
    return parser


def _print_progress(payload: dict) -> None:
    status = payload.get("status")
    if status == "downloading":
        percent = payload.get("percent") or 0
        speed = payload.get("speed") or 0
        total = payload.get("total") or 0
        downloaded = payload.get("downloaded") or 0
        eta = human_eta(payload.get("eta"))
        size = f"{human_bytes(downloaded)}/{human_bytes(total)}" if total else human_bytes(downloaded)
        line = f"\r{percent:5.1f}%  {size}  {human_bytes(speed)}/s  restam {eta}"
        print(line.ljust(70), end="", flush=True)
    elif status == "processing":
        print("\rProcessando com FFmpeg...".ljust(70), end="", flush=True)


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    ffmpeg_dir = engine.find_ffmpeg_dir()
    if not ffmpeg_dir:
        print(
            "FFmpeg não encontrado. Instale com: sudo apt install ffmpeg "
            "(Termux: pkg install ffmpeg) ou use a interface gráfica.",
            file=sys.stderr,
        )
        return 2

    if args.audio:
        is_audio = True
        bitrate = str(args.quality or "192")
        max_height = None
    else:
        is_audio = False
        bitrate = "192"
        try:
            max_height = int(args.quality) if args.quality else None
        except ValueError:
            print("Qualidade inválida para MP4. Use algo como 720.", file=sys.stderr)
            return 2

    outcome: dict[str, Optional[str]] = {"value": None}

    worker = DownloadWorker(
        url=args.url,
        out_dir=Path(args.output).expanduser(),
        is_audio=is_audio,
        max_height=max_height,
        mp3_bitrate=bitrate,
        ffmpeg_dir=ffmpeg_dir,
        on_progress=_print_progress,
        on_log=lambda message: print(("\r" + message).ljust(70)),
        on_done=lambda status: outcome.update(value=status),
        on_error=lambda _error: outcome.update(value="error"),
    )

    print(f"Destino: {Path(args.output).expanduser()}")
    worker.start()
    try:
        worker.join()
    except KeyboardInterrupt:
        print("\nCancelando...")
        worker.cancel()
        worker.join()
    print()
    return 0 if outcome["value"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
