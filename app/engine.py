"""Motor do aplicativo: yt-dlp, FFmpeg e atualizacoes."""

from __future__ import annotations

import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Optional

from . import config

BASE_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = (
    config.app_data_dir() / "bin"
    if getattr(sys, "frozen", False)
    else BASE_DIR / "bin"
)

FFMPEG_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
FFMPEG_LINUX_BASE = "https://johnvansickle.com/ffmpeg/releases"
USER_AGENT = "VideoBaixador/1.1.0"

LineCallback = Callable[[str], None]
ProgressCallback = Callable[[int, int], None]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def ytdlp_version() -> str:
    try:
        return importlib.metadata.version("yt-dlp")
    except importlib.metadata.PackageNotFoundError:
        try:
            import yt_dlp.version  # type: ignore

            return getattr(yt_dlp.version, "__version__", "desconhecida")
        except Exception:
            return "nao instalado"


def update_ytdlp(on_line: LineCallback) -> int:
    """Atualiza o yt-dlp via pip. Retorna o codigo de saida."""
    if is_frozen():
        on_line(
            "Esta é uma versão empacotada (EXE). Atualize o aplicativo "
            "baixando a release mais recente no GitHub."
        )
        return 1

    on_line("Atualizando yt-dlp via pip...")
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            on_line(line)
    code = proc.wait()
    on_line(f"pip finalizou com codigo {code}.")
    return code


def find_ffmpeg() -> Optional[str]:
    """Retorna o caminho do ffmpeg (pasta local primeiro)."""
    local = BIN_DIR / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if local.is_file():
        return str(local)
    return shutil.which("ffmpeg")


def find_ffmpeg_dir() -> Optional[str]:
    exe = find_ffmpeg()
    return str(Path(exe).parent) if exe else None


def ffmpeg_version() -> Optional[str]:
    exe = find_ffmpeg()
    if not exe:
        return None
    try:
        result = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        lines = (result.stdout or "").splitlines()
        return lines[0] if lines else "versao desconhecida"
    except (OSError, subprocess.SubprocessError):
        return None


def _ffmpeg_archive() -> tuple[str, str]:
    """Retorna (url, tipo) do pacote de FFmpeg para a plataforma atual."""
    if sys.platform == "win32":
        return FFMPEG_ZIP_URL, "zip"
    if sys.platform.startswith("linux"):
        machine = platform.machine().lower()
        if machine in {"aarch64", "arm64"}:
            arch = "arm64"
        elif machine.startswith("arm"):
            arch = "armhf"
        else:
            arch = "amd64"
        return f"{FFMPEG_LINUX_BASE}/ffmpeg-release-{arch}-static.tar.xz", "tarxz"
    raise RuntimeError(
        "Instalação automática do FFmpeg disponível no Windows e Linux. "
        "No macOS use: brew install ffmpeg"
    )


def _extract_ffmpeg(archive_path: str, kind: str) -> list[str]:
    extracted: list[str] = []
    if kind == "zip":
        wanted = {"ffmpeg.exe", "ffprobe.exe"}
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.namelist():
                name = Path(member).name.lower()
                if name in wanted:
                    target = BIN_DIR / Path(member).name
                    with archive.open(member) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    extracted.append(target.name)
    else:
        wanted = {"ffmpeg", "ffprobe"}
        with tarfile.open(archive_path, "r:xz") as archive:
            for member in archive.getmembers():
                name = Path(member.name).name
                if name in wanted and member.isfile():
                    src = archive.extractfile(member)
                    if src is None:
                        continue
                    target = BIN_DIR / name
                    with src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    target.chmod(0o755)
                    extracted.append(target.name)
    return extracted


def download_ffmpeg(on_progress: ProgressCallback, on_line: LineCallback) -> None:
    """Baixa o FFmpeg da plataforma atual e extrai para a pasta bin/."""
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    url, kind = _ffmpeg_archive()
    on_line(f"Plataforma: {platform.system()} {platform.machine()}")
    on_line(f"Baixando FFmpeg de {url} ...")

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp_path: Optional[str] = None
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            total = int(response.headers.get("Content-Length") or 0)
            suffix = ".zip" if kind == "zip" else ".tar.xz"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp_path = tmp.name
                done = 0
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    tmp.write(chunk)
                    done += len(chunk)
                    on_progress(done, total)

        on_line("Download concluido. Extraindo...")
        extracted = _extract_ffmpeg(tmp_path, kind)
        if not extracted:
            raise RuntimeError("O pacote baixado nao continha o FFmpeg esperado.")
        on_line("FFmpeg instalado em: " + str(BIN_DIR))
        on_line("Arquivos: " + ", ".join(sorted(extracted)))
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
