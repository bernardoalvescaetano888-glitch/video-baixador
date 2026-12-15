"""Interface grafica do Video Baixador (CustomTkinter)."""

from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from typing import Any, Optional

import customtkinter as ctk

from . import __version__, config, engine
from .downloader import DownloadWorker
from .utils import human_bytes, human_eta

MP4_QUALITIES: dict[str, Optional[int]] = {
    "Melhor disponível": None,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
}
MP3_BITRATES = ["320 kbps", "192 kbps", "128 kbps", "64 kbps"]

CARD_COLOR = ("gray92", "gray15")
MUTED = ("gray40", "gray60")
SUCCESS = "#3fa96b"
WARNING = "#d99a2b"
DANGER = "#d95f5f"


class VideoBaixadorApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Video Baixador")
        self.geometry("1020x800")
        self.minsize(900, 700)

        self.cfg = config.load()
        self.quality_choices: dict[str, str] = {
            "MP4": self.cfg.get("mp4_quality", "Melhor disponível"),
            "MP3": self.cfg.get("mp3_bitrate", "192 kbps"),
        }
        self.worker: Optional[DownloadWorker] = None
        self.engine_busy = False
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._closing = False

        self._build()
        self._refresh_engine_status()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(80, self._drain_events)

    # ------------------------------------------------------------------ UI
    def _card(self, parent: Any) -> ctk.CTkFrame:
        return ctk.CTkFrame(parent, corner_radius=12, fg_color=CARD_COLOR)

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 6))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="Video Baixador",
            font=ctk.CTkFont(size=30, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="Vídeos em MP4 e áudios em MP3 · yt-dlp + FFmpeg",
            font=ctk.CTkFont(size=14),
            text_color=MUTED,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.tabview = ctk.CTkTabview(self, corner_radius=12)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=24, pady=(6, 12))
        self.tabview.add("Baixar")
        self.tabview.add("Motor & Atualizações")

        self._build_download_tab(self.tabview.tab("Baixar"))
        self._build_engine_tab(self.tabview.tab("Motor & Atualizações"))

        ctk.CTkLabel(
            self,
            text=f"v{__version__} · config em {config.CONFIG_PATH}",
            font=ctk.CTkFont(size=11),
            text_color=MUTED,
            anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=26, pady=(0, 10))

    # -------------------------------------------------------- aba de download
    def _build_download_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(4, weight=1)

        # Link
        link_card = self._card(tab)
        link_card.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        link_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            link_card, text="Link do vídeo", font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(12, 4))
        self.url_entry = ctk.CTkEntry(
            link_card,
            height=38,
            placeholder_text="Cole aqui o link (YouTube, TikTok, Instagram, Vimeo…)",
        )
        self.url_entry.grid(row=1, column=0, sticky="ew", padx=(16, 8), pady=(0, 14))
        ctk.CTkButton(
            link_card, text="Colar", width=90, height=38, command=self._paste_link
        ).grid(row=1, column=1, padx=(0, 16), pady=(0, 14))

        # Opcoes
        options = self._card(tab)
        options.grid(row=1, column=0, sticky="ew", padx=16, pady=8)
        options.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            options, text="Formato", font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(12, 4))
        ctk.CTkLabel(
            options, text="Qualidade", font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=0, column=1, sticky="w", padx=16, pady=(12, 4))

        self.format_var = tk.StringVar(
            master=self, value=self.cfg.get("format", "MP4")
        )
        self.format_seg = ctk.CTkSegmentedButton(
            options,
            values=["MP4", "MP3"],
            variable=self.format_var,
            command=self._on_format_change,
            height=36,
        )
        self.format_seg.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 12))

        quality_values = self._quality_values_for(self.format_var.get())
        self.quality_combo = ctk.CTkComboBox(
            options,
            values=quality_values,
            state="readonly",
            height=36,
            command=self._on_quality_change,
        )
        self.quality_combo.set(
            self.quality_choices.get(self.format_var.get(), quality_values[0])
        )
        self.quality_combo.grid(row=1, column=1, sticky="ew", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            options,
            text="Pasta de destino",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=2, column=0, columnspan=2, sticky="w", padx=16, pady=(0, 4))

        self.dest_var = tk.StringVar(
            master=self,
            value=self.cfg.get("download_dir", str(Path.home() / "Downloads")),
        )
        self.dest_entry = ctk.CTkEntry(options, textvariable=self.dest_var, height=36)
        self.dest_entry.grid(
            row=3, column=0, sticky="ew", padx=(16, 8), pady=(0, 16)
        )
        ctk.CTkButton(
            options,
            text="Escolher…",
            width=110,
            height=36,
            fg_color="transparent",
            border_width=1,
            command=self._choose_folder,
        ).grid(row=3, column=1, sticky="w", padx=(0, 16), pady=(0, 16))

        # Acoes
        actions = ctk.CTkFrame(tab, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", padx=16, pady=4)
        self.download_btn = ctk.CTkButton(
            actions,
            text="Baixar",
            height=44,
            width=190,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self._start_download,
        )
        self.download_btn.pack(side="left")
        self.cancel_btn = ctk.CTkButton(
            actions,
            text="Cancelar",
            height=44,
            width=120,
            fg_color="transparent",
            border_width=1,
            state="disabled",
            command=self._cancel_download,
        )
        self.cancel_btn.pack(side="left", padx=10)
        self.open_btn = ctk.CTkButton(
            actions,
            text="Abrir pasta",
            height=44,
            width=130,
            fg_color="transparent",
            border_width=1,
            command=self._open_folder,
        )
        self.open_btn.pack(side="right")

        # Progresso
        progress_card = self._card(tab)
        progress_card.grid(row=3, column=0, sticky="ew", padx=16, pady=8)
        progress_card.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(progress_card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 2))
        top.grid_columnconfigure(0, weight=1)
        self.media_title = ctk.CTkLabel(
            top,
            text="Nenhum download em andamento",
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        )
        self.media_title.grid(row=0, column=0, sticky="w")
        self.percent_label = ctk.CTkLabel(
            top, text="0%", font=ctk.CTkFont(size=16, weight="bold")
        )
        self.percent_label.grid(row=0, column=1, sticky="e")

        self.progress_bar = ctk.CTkProgressBar(progress_card, height=12)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=16, pady=(4, 6))

        self.status_label = ctk.CTkLabel(
            progress_card,
            text="Aguardando um link…",
            font=ctk.CTkFont(size=12),
            text_color=MUTED,
            anchor="w",
        )
        self.status_label.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))

        # Registro
        log_frame = self._card(tab)
        log_frame.grid(row=4, column=0, sticky="nsew", padx=16, pady=(8, 16))
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            log_frame,
            text="Registro",
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(10, 4))
        self.log_box = ctk.CTkTextbox(
            log_frame, height=140, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        self.log_box.configure(state="disabled")
        self._append_log("Pronto. Cole um link e clique em Baixar.")

    # --------------------------------------------------------- aba do motor
    def _build_engine_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)

        ytdlp_card = self._card(tab)
        ytdlp_card.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        ytdlp_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            ytdlp_card,
            text="yt-dlp",
            font=ctk.CTkFont(size=18, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(
            ytdlp_card,
            text="Motor de download. Atualize quando os links pararem de funcionar.",
            font=ctk.CTkFont(size=12),
            text_color=MUTED,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=16, pady=(0, 4))
        self.ytdlp_version_label = ctk.CTkLabel(
            ytdlp_card, text="Versão instalada: …", anchor="w"
        )
        self.ytdlp_version_label.grid(row=2, column=0, sticky="w", padx=16, pady=(4, 12))
        self.update_ytdlp_btn = ctk.CTkButton(
            ytdlp_card,
            text="Atualizar yt-dlp",
            width=170,
            height=36,
            command=self._start_ytdlp_update,
        )
        self.update_ytdlp_btn.grid(row=2, column=1, padx=16, pady=(4, 12))

        ffmpeg_card = self._card(tab)
        ffmpeg_card.grid(row=1, column=0, sticky="ew", padx=16, pady=8)
        ffmpeg_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            ffmpeg_card,
            text="FFmpeg",
            font=ctk.CTkFont(size=18, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(
            ffmpeg_card,
            text="Necessário para juntar vídeo + áudio e converter para MP3.",
            font=ctk.CTkFont(size=12),
            text_color=MUTED,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=16, pady=(0, 4))
        self.ffmpeg_status_label = ctk.CTkLabel(
            ffmpeg_card, text="Verificando…", anchor="w"
        )
        self.ffmpeg_status_label.grid(
            row=2, column=0, sticky="w", padx=16, pady=(4, 12)
        )
        self.update_ffmpeg_btn = ctk.CTkButton(
            ffmpeg_card,
            text="Baixar / Atualizar FFmpeg",
            width=200,
            height=36,
            command=self._start_ffmpeg_update,
        )
        self.update_ffmpeg_btn.grid(row=2, column=1, padx=16, pady=(4, 12))
        self.ffmpeg_progress = ctk.CTkProgressBar(ffmpeg_card, height=10)
        self.ffmpeg_progress.set(0)
        self.ffmpeg_progress.grid(
            row=3, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 14)
        )

        log_frame = self._card(tab)
        log_frame.grid(row=2, column=0, sticky="nsew", padx=16, pady=(8, 16))
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            log_frame,
            text="Registro do motor",
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(10, 4))
        self.engine_log_box = ctk.CTkTextbox(
            log_frame, height=160, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.engine_log_box.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        self.engine_log_box.configure(state="disabled")
        self._append_engine_log(
            "Aqui você atualiza o yt-dlp e instala o FFmpeg sem sair do app."
        )

    # ------------------------------------------------------------- helpers
    def _quality_values_for(self, fmt: str) -> list[str]:
        return list(MP4_QUALITIES) if fmt == "MP4" else list(MP3_BITRATES)

    def _on_format_change(self, value: str) -> None:
        values = self._quality_values_for(value)
        self.quality_combo.configure(values=values)
        self.quality_combo.set(self.quality_choices.get(value, values[0]))

    def _on_quality_change(self, value: str) -> None:
        self.quality_choices[self.format_var.get()] = value

    def _paste_link(self) -> None:
        try:
            text = self.clipboard_get().strip()
        except Exception:
            self.status_label.configure(text="Não foi possível ler a área de transferência.")
            return
        if text:
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, text)

    def _choose_folder(self) -> None:
        folder = filedialog.askdirectory(
            title="Escolher pasta de destino",
            initialdir=self.dest_var.get() or str(Path.home()),
        )
        if folder:
            self.dest_var.set(folder)

    def _open_folder(self) -> None:
        path = Path(self.dest_var.get()).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                os.system(f'open "{path}"')
            else:
                os.system(f'xdg-open "{path}"')
        except OSError as exc:
            self.status_label.configure(text=f"Não foi possível abrir a pasta: {exc}")

    def _append_log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _append_engine_log(self, text: str) -> None:
        self.engine_log_box.configure(state="normal")
        self.engine_log_box.insert("end", text + "\n")
        self.engine_log_box.see("end")
        self.engine_log_box.configure(state="disabled")

    # ------------------------------------------------------------ download
    def _start_download(self) -> None:
        if self.worker and self.worker.is_alive():
            return

        url = self.url_entry.get().strip()
        if not url:
            self.status_label.configure(text="Cole um link primeiro.")
            return
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url

        out_dir = Path(self.dest_var.get()).expanduser()
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.status_label.configure(text=f"Pasta inválida: {exc}")
            return

        ffmpeg_dir = engine.find_ffmpeg_dir()
        if not ffmpeg_dir:
            self.status_label.configure(
                text="FFmpeg não encontrado. Instale na aba “Motor & Atualizações”."
            )
            self.tabview.set("Motor & Atualizações")
            return

        fmt = self.format_var.get()
        is_audio = fmt == "MP3"
        if is_audio:
            bitrate = self.quality_combo.get().split()[0]
            max_height = None
        else:
            bitrate = "192"
            max_height = MP4_QUALITIES.get(self.quality_combo.get())

        self.download_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.progress_bar.set(0)
        self.percent_label.configure(text="0%")
        self.media_title.configure(text="Preparando…")
        self.status_label.configure(text="Lendo informações do link…")
        self._append_log(f"--- Novo download ({fmt}) ---")

        self.worker = DownloadWorker(
            url=url,
            out_dir=out_dir,
            is_audio=is_audio,
            max_height=max_height,
            mp3_bitrate=bitrate,
            ffmpeg_dir=ffmpeg_dir,
            on_progress=lambda p: self._post("progress", p),
            on_log=lambda m: self._post("log", m),
            on_done=lambda s: self._post("download_done", s),
            on_error=lambda e: self._post("download_error", e),
        )
        self.worker.start()

    def _cancel_download(self) -> None:
        if self.worker and self.worker.is_alive():
            self.worker.cancel()
            self.cancel_btn.configure(state="disabled")
            self.status_label.configure(text="Cancelando…")
            self._append_log("Cancelamento solicitado…")

    def _apply_progress(self, payload: dict[str, Any]) -> None:
        status = payload.get("status")
        percent = float(payload.get("percent") or 0)
        self.progress_bar.set(max(0.0, min(percent / 100.0, 1.0)))
        self.percent_label.configure(text=f"{percent:.0f}%")

        title = payload.get("title")
        if title:
            display = title if len(title) <= 70 else title[:67] + "…"
            self.media_title.configure(text=display)

        if status == "starting":
            self.status_label.configure(text="Preparando download…")
        elif status == "downloading":
            parts = []
            downloaded = payload.get("downloaded") or 0
            total = payload.get("total") or 0
            if total:
                parts.append(f"{human_bytes(downloaded)} / {human_bytes(total)}")
            else:
                parts.append(human_bytes(downloaded))
            speed = payload.get("speed") or 0
            if speed:
                parts.append(human_bytes(speed) + "/s")
            eta = payload.get("eta")
            if eta is not None:
                parts.append("restam " + human_eta(eta))
            self.status_label.configure(text="Baixando · " + " · ".join(parts))
        elif status == "processing":
            self.status_label.configure(
                text="Processando com FFmpeg (juntando/convertendo)…"
            )

    def _finish_download(self, outcome: str) -> None:
        self.download_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        if outcome == "success":
            self.progress_bar.set(1)
            self.percent_label.configure(text="100%")
            self.status_label.configure(text="Concluído com sucesso.")
        elif outcome == "cancelled":
            self.status_label.configure(text="Download cancelado.")
        self.worker = None

    # -------------------------------------------------------------- motor
    def _refresh_engine_status(self) -> None:
        self.ytdlp_version_label.configure(
            text="Versão instalada: " + engine.ytdlp_version()
        )
        version = engine.ffmpeg_version()
        if version:
            self.ffmpeg_status_label.configure(text=version, text_color=SUCCESS)
        else:
            self.ffmpeg_status_label.configure(
                text="FFmpeg não encontrado", text_color=WARNING
            )

    def _set_engine_busy(self, busy: bool) -> None:
        self.engine_busy = busy
        state = "disabled" if busy else "normal"
        self.update_ytdlp_btn.configure(state=state)
        self.update_ffmpeg_btn.configure(state=state)

    def _start_ytdlp_update(self) -> None:
        if self.engine_busy:
            return
        self._set_engine_busy(True)
        self._append_engine_log("--- Atualização do yt-dlp ---")
        threading.Thread(target=self._ytdlp_update_task, daemon=True).start()

    def _ytdlp_update_task(self) -> None:
        try:
            code = engine.update_ytdlp(lambda line: self._post("engine_log", line))
            if code == 0:
                self._post(
                    "engine_log",
                    "yt-dlp atualizado. Reinicie o app para usar a nova versão.",
                )
            else:
                self._post("engine_log", "A atualização falhou. Veja o log acima.")
        except Exception as exc:  # noqa: BLE001
            self._post("engine_log", f"Erro ao atualizar yt-dlp: {exc}")
        finally:
            self._post("engine_refresh", None)

    def _start_ffmpeg_update(self) -> None:
        if self.engine_busy:
            return
        self._set_engine_busy(True)
        self.ffmpeg_progress.set(0)
        self._append_engine_log("--- Instalação / atualização do FFmpeg ---")
        threading.Thread(target=self._ffmpeg_update_task, daemon=True).start()

    def _ffmpeg_update_task(self) -> None:
        def on_progress(done: int, total: int) -> None:
            self._post("ffmpeg_progress", (done, total))

        try:
            engine.download_ffmpeg(
                on_progress, lambda line: self._post("engine_log", line)
            )
            self._post("ffmpeg_progress", (1, 1))
            self._post("engine_log", "FFmpeg pronto para uso.")
        except Exception as exc:  # noqa: BLE001
            self._post("engine_log", f"Erro ao baixar FFmpeg: {exc}")
        finally:
            self._post("engine_refresh", None)

    # ----------------------------------------------------------- fila UI
    def _post(self, kind: str, payload: Any) -> None:
        self.events.put((kind, payload))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "progress":
                    self._apply_progress(payload)
                elif kind == "log":
                    self._append_log(str(payload))
                elif kind == "download_done":
                    self._finish_download(str(payload))
                elif kind == "download_error":
                    self.status_label.configure(
                        text="Falhou. Veja o registro para detalhes."
                    )
                    self._finish_download("error")
                elif kind == "engine_log":
                    self._append_engine_log(str(payload))
                elif kind == "ffmpeg_progress":
                    done, total = payload
                    self.ffmpeg_progress.set(
                        (done / total) if total else 0.5
                    )
                elif kind == "engine_refresh":
                    self._set_engine_busy(False)
                    self._refresh_engine_status()
        except queue.Empty:
            pass
        if not self._closing and self.winfo_exists():
            self.after(80, self._drain_events)

    # ------------------------------------------------------------- fechar
    def _collect_config(self) -> dict[str, Any]:
        return {
            "download_dir": self.dest_var.get(),
            "format": self.format_var.get(),
            "mp4_quality": self.quality_choices.get("MP4", "Melhor disponível"),
            "mp3_bitrate": self.quality_choices.get("MP3", "192 kbps"),
        }

    def _on_close(self) -> None:
        self._closing = True
        config.save(self._collect_config())
        if self.worker and self.worker.is_alive():
            self.worker.cancel()
        self.destroy()
