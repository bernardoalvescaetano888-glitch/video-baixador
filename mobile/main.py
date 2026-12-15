"""Versao Android (APK) do Video Baixador.

A interface desktop usa CustomTkinter/Tk, que nao roda no Android.
Esta versao usa Kivy e embute o yt-dlp (pasta vendor, criada no build).

Sem FFmpeg dentro do APK: o video e baixado em arquivo unico (MP4) e o
audio em M4A. A conversao para MP3 continua no app desktop.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
if VENDOR.is_dir():
    sys.path.insert(0, str(VENDOR))

import yt_dlp
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

APP_NAME = "Video Baixador"

BG = (0.06, 0.07, 0.09, 1)
CARD = (0.09, 0.11, 0.14, 1)
TEXT = (0.93, 0.95, 0.98, 1)
MUTED = (0.60, 0.65, 0.72, 1)
ACCENT = (0.23, 0.51, 0.96, 1)
NEUTRAL = (0.35, 0.38, 0.44, 1)

QUALITIES: dict[str, Optional[int]] = {
    "Melhor": None,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
}


# ---------------------------------------------------------------- utilidades
def human_bytes(value: Optional[float]) -> str:
    if not value:
        return "0 B"
    units = ["B", "KB", "MB", "GB"]
    size = float(value)
    index = 0
    while size >= 1024 and index < len(units) - 1:
        size /= 1024
        index += 1
    return f"{size:.1f} {units[index]}"


def human_eta(seconds: Optional[float]) -> str:
    if seconds is None:
        return "--:--"
    seconds = int(seconds)
    minutes, secs = divmod(seconds, 60)
    return f"{minutes:02d}:{secs:02d}"


def download_dir() -> Path:
    """Pasta sempre gravavel no Android (visivel via USB/gerenciador)."""
    try:
        from jnius import autoclass  # type: ignore

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        external = activity.getExternalFilesDir(None)
        if external is not None:
            return Path(external.getAbsolutePath()) / "Download"
    except Exception:
        pass
    try:
        return Path(App.get_running_app().user_data_dir) / "Download"
    except Exception:
        return Path.home() / "Download"


def publish_to_downloads(path: Path, log: Callable[[str], None]) -> None:
    """Move o arquivo para a pasta Downloads publica (Android 10+)."""
    try:
        from android import mActivity  # type: ignore
        from jnius import autoclass  # type: ignore
    except Exception:
        log(f"Arquivo salvo em: {path}")
        return

    try:
        version = autoclass("android.os.Build$VERSION")
        if version.SDK_INT < 29:
            log(f"Arquivo salvo em: {path}")
            return

        resolver = mActivity.getContentResolver()
        downloads = autoclass("android.provider.MediaStore$Downloads")
        columns = autoclass("android.provider.MediaStore$MediaColumns")
        values = autoclass("android.content.ContentValues")()
        values.put(columns.DISPLAY_NAME, path.name)
        mime = (
            "audio/mp4"
            if path.suffix.lower() in {".m4a", ".mp3", ".aac"}
            else "video/mp4"
        )
        values.put(columns.MIME_TYPE, mime)

        uri = resolver.insert(downloads.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            raise RuntimeError("MediaStore recusou o arquivo")
        stream = resolver.openOutputStream(uri)
        stream.write(path.read_bytes())
        stream.flush()
        stream.close()
        path.unlink()
        log(f"Salvo em Downloads: {path.name}")
    except Exception as exc:  # noqa: BLE001 - melhor manter o arquivo do que perder
        log(f"Arquivo salvo em: {path} (falha ao publicar: {exc})")


# ------------------------------------------------------------------ download
class _Logger:
    def __init__(self, on_log: Callable[[str], None]) -> None:
        self._on_log = on_log

    def debug(self, message: str) -> None:
        if not message.startswith("[debug]"):
            self._on_log(message)

    def info(self, message: str) -> None:
        self._on_log(message)

    def warning(self, message: str) -> None:
        self._on_log("Aviso: " + message)

    def error(self, message: str) -> None:
        self._on_log("Erro: " + message)


class _Cancelled(Exception):
    pass


class Downloader:
    def __init__(
        self,
        on_progress: Callable[[dict[str, Any]], None],
        on_log: Callable[[str], None],
        on_done: Callable[[str, Optional[str]], None],
    ) -> None:
        self.on_progress = on_progress
        self.on_log = on_log
        self.on_done = on_done
        self._cancel = threading.Event()
        self._last_update = 0.0

    def start(
        self, url: str, is_audio: bool, max_height: Optional[int], out_dir: Path
    ) -> None:
        threading.Thread(
            target=self._run,
            args=(url, is_audio, max_height, out_dir),
            daemon=True,
        ).start()

    def cancel(self) -> None:
        self._cancel.set()

    # -- yt-dlp ---------------------------------------------------------
    def _hook(self, data: dict[str, Any]) -> None:
        if self._cancel.is_set():
            raise _Cancelled()
        if data.get("status") != "downloading":
            return
        now = time.monotonic()
        if now - self._last_update < 0.2:
            return
        self._last_update = now
        total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        downloaded = data.get("downloaded_bytes") or 0
        self.on_progress(
            {
                "percent": (downloaded / total * 100) if total else 0,
                "downloaded": downloaded,
                "total": total,
                "speed": data.get("speed") or 0,
                "eta": data.get("eta"),
            }
        )

    def _options(
        self, out_dir: Path, is_audio: bool, max_height: Optional[int]
    ) -> dict[str, Any]:
        if is_audio:
            fmt = "ba[ext=m4a]/ba/b"
        elif max_height:
            fmt = (
                f"b[height<={max_height}][ext=mp4]/"
                f"b[height<={max_height}]/b[ext=mp4]/b"
            )
        else:
            fmt = "b[ext=mp4]/b"
        return {
            "outtmpl": str(out_dir / "%(title)s.%(ext)s"),
            "format": fmt,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "logger": _Logger(self.on_log),
            "progress_hooks": [self._hook],
            "retries": 5,
            "socket_timeout": 30,
        }

    def _run(
        self,
        url: str,
        is_audio: bool,
        max_height: Optional[int],
        out_dir: Path,
    ) -> None:
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            before = set(out_dir.glob("*"))
            self.on_log(f"Destino: {out_dir}")
            with yt_dlp.YoutubeDL(self._options(out_dir, is_audio, max_height)) as ydl:
                ydl.download([url])
        except Exception as exc:  # noqa: BLE001
            if self._cancel.is_set():
                self.on_done("cancelled", None)
            else:
                self.on_done("error", str(exc) or exc.__class__.__name__)
            return

        for path in sorted(out_dir.glob("*")):
            if path.is_file() and path not in before:
                publish_to_downloads(path, self.on_log)
        self.on_done("success", None)


# --------------------------------------------------------------------- UI
def _label(
    text: str,
    size: int = 14,
    color: tuple = TEXT,
    height: Optional[int] = None,
    bold: bool = False,
) -> Label:
    widget = Label(
        text=text,
        font_size=dp(size),
        color=color,
        bold=bold,
        halign="left",
        valign="middle",
    )
    widget.bind(
        size=lambda w, _value: setattr(w, "text_size", (w.width, None))
    )
    if height:
        widget.size_hint_y = None
        widget.height = dp(height)
    return widget


def _input(**kwargs: Any) -> TextInput:
    return TextInput(
        multiline=False,
        font_size=dp(16),
        background_color=CARD,
        foreground_color=TEXT,
        cursor_color=TEXT,
        padding=[dp(12), dp(12)],
        **kwargs,
    )


def _spinner(values: list[str]) -> Spinner:
    return Spinner(
        text=values[0],
        values=values,
        font_size=dp(14),
        background_normal="",
        background_color=CARD,
        color=TEXT,
    )


def _button(text: str, color: tuple = ACCENT) -> Button:
    return Button(
        text=text,
        font_size=dp(16),
        bold=True,
        background_normal="",
        background_color=color,
    )


class Root(BoxLayout):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            orientation="vertical", padding=dp(16), spacing=dp(10), **kwargs
        )
        self._downloader: Optional[Downloader] = None

        self.add_widget(_label(APP_NAME, 26, bold=True, height=42))
        self.add_widget(
            _label("Vídeo em MP4 · áudio em M4A", 13, MUTED, height=22)
        )

        self.url_input = _input(
            hint_text="Cole o link do vídeo", size_hint_y=None, height=dp(48)
        )
        self.add_widget(self.url_input)

        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        self.format_spinner = _spinner(["MP4 (vídeo)", "M4A (áudio)"])
        self.format_spinner.bind(text=self._on_format_change)
        self.quality_spinner = _spinner(list(QUALITIES))
        row.add_widget(self.format_spinner)
        row.add_widget(self.quality_spinner)
        self.add_widget(row)

        buttons = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        self.download_btn = _button("Baixar")
        self.download_btn.bind(on_release=lambda *_: self.start_download())
        self.cancel_btn = _button("Cancelar", NEUTRAL)
        self.cancel_btn.disabled = True
        self.cancel_btn.bind(on_release=lambda *_: self.cancel_download())
        buttons.add_widget(self.download_btn)
        buttons.add_widget(self.cancel_btn)
        self.add_widget(buttons)

        self.progress = ProgressBar(
            max=100, value=0, size_hint_y=None, height=dp(12)
        )
        self.add_widget(self.progress)

        self.status = _label("Cole um link para começar.", 13, MUTED, height=24)
        self.add_widget(self.status)

        self.log = TextInput(
            readonly=True,
            font_size=dp(11),
            background_color=CARD,
            foreground_color=MUTED,
            cursor_color=CARD,
        )
        self.add_widget(self.log)

    # -- acoes ----------------------------------------------------------
    def _on_format_change(self, _spinner: Spinner, value: str) -> None:
        self.quality_spinner.disabled = value.startswith("M4A")

    def start_download(self) -> None:
        url = self.url_input.text.strip()
        if not url:
            self.set_status("Cole um link primeiro.")
            return
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url

        is_audio = self.format_spinner.text.startswith("M4A")
        max_height = None if is_audio else QUALITIES.get(self.quality_spinner.text)

        self.progress.value = 0
        self.log.text = ""
        self.set_status("Lendo informações do link…")
        self.download_btn.disabled = True
        self.cancel_btn.disabled = False

        self._downloader = Downloader(
            on_progress=self._on_progress,
            on_log=self._on_log,
            on_done=self._on_done,
        )
        self._downloader.start(url, is_audio, max_height, download_dir())

    def cancel_download(self) -> None:
        if self._downloader:
            self._downloader.cancel()
            self.cancel_btn.disabled = True
            self.set_status("Cancelando…")

    def set_status(self, text: str) -> None:
        self.status.text = text

    # -- callbacks do worker (thread) ------------------------------------
    def _on_progress(self, payload: dict[str, Any]) -> None:
        Clock.schedule_once(lambda _dt: self._apply_progress(payload), 0)

    def _on_log(self, message: str) -> None:
        Clock.schedule_once(lambda _dt: self._append_log(message), 0)

    def _on_done(self, outcome: str, message: Optional[str]) -> None:
        Clock.schedule_once(lambda _dt: self._finish(outcome, message), 0)

    def _apply_progress(self, payload: dict[str, Any]) -> None:
        percent = float(payload.get("percent") or 0)
        self.progress.value = percent
        parts = []
        if payload.get("total"):
            parts.append(
                f"{human_bytes(payload['downloaded'])} / {human_bytes(payload['total'])}"
            )
        if payload.get("speed"):
            parts.append(human_bytes(payload["speed"]) + "/s")
        if payload.get("eta") is not None:
            parts.append("restam " + human_eta(payload["eta"]))
        self.set_status("Baixando · " + " · ".join(parts) if parts else "Baixando…")

    def _append_log(self, message: str) -> None:
        self.log.text += message + "\n"
        self.log.scroll_y = 0

    def _finish(self, outcome: str, message: Optional[str]) -> None:
        self.download_btn.disabled = False
        self.cancel_btn.disabled = True
        self._downloader = None
        if outcome == "success":
            self.progress.value = 100
            self.set_status("Concluído! Arquivo na pasta Downloads.")
        elif outcome == "cancelled":
            self.set_status("Download cancelado.")
        else:
            self.set_status("Falhou. Veja o registro.")
            if message:
                self._append_log("Erro: " + message)


class MobileApp(App):
    def build(self) -> Root:
        Window.clearcolor = BG
        Window.softinput_mode = "below_target"
        self.title = APP_NAME
        return Root()


if __name__ == "__main__":
    MobileApp().run()
