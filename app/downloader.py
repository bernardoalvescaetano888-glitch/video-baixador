"""Download de videos e audios com yt-dlp."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable, Optional

import yt_dlp

ProgressCallback = Callable[[dict[str, Any]], None]
LogCallback = Callable[[str], None]
DoneCallback = Callable[[str], None]
ErrorCallback = Callable[[str], None]


class DownloadCancelled(Exception):
    """Levantada dentro do hook para interromper o download."""


class YdlLogger:
    def __init__(self, on_log: LogCallback) -> None:
        self._on_log = on_log

    def debug(self, msg: str) -> None:
        if msg.startswith("[debug]"):
            return
        self._on_log(msg)

    def info(self, msg: str) -> None:
        self._on_log(msg)

    def warning(self, msg: str) -> None:
        self._on_log("Aviso: " + msg)

    def error(self, msg: str) -> None:
        self._on_log("Erro: " + msg)


def build_format_selector(is_audio: bool, max_height: Optional[int]) -> str:
    if is_audio:
        return "ba/b"
    if max_height is None:
        return "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"
    h = max_height
    return (
        f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/"
        f"b[height<={h}][ext=mp4]/"
        f"bv*[height<={h}]+ba/b[height<={h}]/b"
    )


class DownloadWorker(threading.Thread):
    """Executa um download em segundo plano e reporta progresso por callbacks."""

    def __init__(
        self,
        url: str,
        out_dir: Path,
        is_audio: bool,
        max_height: Optional[int] = None,
        mp3_bitrate: str = "192",
        ffmpeg_dir: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        on_log: Optional[LogCallback] = None,
        on_done: Optional[DoneCallback] = None,
        on_error: Optional[ErrorCallback] = None,
    ) -> None:
        super().__init__(daemon=True, name="download-worker")
        self.url = url
        self.out_dir = out_dir
        self.is_audio = is_audio
        self.max_height = max_height
        self.mp3_bitrate = mp3_bitrate
        self.ffmpeg_dir = ffmpeg_dir
        self.on_progress = on_progress or (lambda _p: None)
        self.on_log = on_log or (lambda _m: None)
        self.on_done = on_done or (lambda _s: None)
        self.on_error = on_error or (lambda _e: None)
        self._cancel = threading.Event()

    # -- controle ---------------------------------------------------------
    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    # -- opcoes do yt-dlp ---------------------------------------------------
    def _options(self) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "outtmpl": str(self.out_dir / "%(title)s.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "logger": YdlLogger(self.on_log),
            "progress_hooks": [self._progress_hook],
            "postprocessor_hooks": [self._postprocessor_hook],
            "format": build_format_selector(self.is_audio, self.max_height),
            "prefer_ffmpeg": True,
            "concurrent_fragment_downloads": 4,
            "retries": 10,
            "fragment_retries": 10,
            "socket_timeout": 30,
            "windowsfilenames": True,
            "overwrites": False,
            "continuedl": True,
        }
        if self.ffmpeg_dir:
            opts["ffmpeg_location"] = self.ffmpeg_dir

        if self.is_audio:
            opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": self.mp3_bitrate,
                }
            ]
        else:
            opts["merge_output_format"] = "mp4"
            opts["postprocessors"] = [
                {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}
            ]
        return opts

    # -- hooks -------------------------------------------------------------
    def _progress_hook(self, data: dict[str, Any]) -> None:
        if self._cancel.is_set():
            raise DownloadCancelled("download cancelado")

        status = data.get("status")
        info = data.get("info_dict") or {}

        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            percent = (downloaded / total * 100.0) if total else 0.0
            self.on_progress(
                {
                    "status": "downloading",
                    "title": info.get("title") or "",
                    "percent": percent,
                    "downloaded": downloaded,
                    "total": total,
                    "speed": data.get("speed") or 0,
                    "eta": data.get("eta"),
                    "filename": Path(data.get("filename") or "").name,
                }
            )
        elif status == "finished":
            self.on_progress(
                {
                    "status": "processing",
                    "title": info.get("title") or "",
                    "percent": 100.0,
                    "downloaded": data.get("total_bytes") or 0,
                    "total": data.get("total_bytes") or 0,
                    "speed": 0,
                    "eta": None,
                    "filename": Path(data.get("filename") or "").name,
                }
            )

    def _postprocessor_hook(self, data: dict[str, Any]) -> None:
        if self._cancel.is_set():
            raise DownloadCancelled("download cancelado")
        if data.get("status") == "started":
            name = data.get("postprocessor") or "processamento"
            self.on_log(f"Processando: {name} ...")

    # -- execucao ----------------------------------------------------------
    def run(self) -> None:
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            self.on_log(f"Iniciando: {self.url}")

            with yt_dlp.YoutubeDL(self._options()) as ydl:
                info = ydl.extract_info(self.url, download=False)
                if info is None:
                    raise RuntimeError("Nao foi possivel ler as informacoes do link.")
                if "entries" in info:
                    entries = [e for e in info.get("entries") or [] if e]
                    if not entries:
                        raise RuntimeError("Nenhum item encontrado no link.")
                    info = entries[0]

                title = info.get("title") or "video"
                duration = info.get("duration")
                self.on_progress(
                    {
                        "status": "starting",
                        "title": title,
                        "percent": 0.0,
                        "downloaded": 0,
                        "total": 0,
                        "speed": 0,
                        "eta": duration,
                        "filename": "",
                    }
                )
                self.on_log(f"Titulo: {title}")

                if self._cancel.is_set():
                    raise DownloadCancelled("download cancelado")
                ydl.download([self.url])

        except DownloadCancelled:
            self.on_log("Download cancelado.")
            self.on_done("cancelled")
            return
        except Exception as exc:  # noqa: BLE001 - reportamos qualquer falha na UI
            if self._cancel.is_set():
                self.on_log("Download cancelado.")
                self.on_done("cancelled")
            else:
                message = str(exc).strip() or exc.__class__.__name__
                self.on_log("Falhou: " + message)
                self.on_error(message)
            return

        self.on_log("Concluido com sucesso.")
        self.on_done("success")
