"""Interface web leve e responsiva - ideal para celular (Android/Termux).

Uso:
    python -m app.web                 # abre em http://127.0.0.1:8080
    python -m app.web --host 0.0.0.0  # acessível na rede local

No celular: instale Termux + python + ffmpeg + yt-dlp e rode o comando acima,
depois abra o endereço no navegador do próprio aparelho.
"""

from __future__ import annotations

import argparse
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from . import engine
from .downloader import DownloadWorker

STATE_LOCK = threading.Lock()
STATE: dict[str, Any] = {
    "status": "idle",  # idle | running | success | cancelled | error
    "progress": {},
    "logs": [],
    "log_seq": 0,
    "error": None,
    "title": "",
    "output": str(Path.home() / "Downloads"),
}
WORKER: Optional[DownloadWorker] = None


def _add_log(text: str) -> None:
    with STATE_LOCK:
        STATE["log_seq"] += 1
        STATE["logs"].append({"id": STATE["log_seq"], "text": text})
        STATE["logs"] = STATE["logs"][-100:]


def _set_progress(payload: dict[str, Any]) -> None:
    with STATE_LOCK:
        STATE["progress"] = payload
        if payload.get("title"):
            STATE["title"] = payload["title"]


def _start(url: str, mode: str, quality: str, output: str) -> tuple[bool, str]:
    global WORKER
    with STATE_LOCK:
        if WORKER is not None and WORKER.is_alive():
            return False, "Já existe um download em andamento."
        STATE.update(
            status="running",
            progress={},
            logs=[],
            log_seq=0,
            error=None,
            title="",
            output=output,
        )

    ffmpeg_dir = engine.find_ffmpeg_dir()
    if not ffmpeg_dir:
        with STATE_LOCK:
            STATE["status"] = "error"
            STATE["error"] = "FFmpeg não encontrado. Instale: pkg install ffmpeg (Termux) ou apt install ffmpeg."
        return False, STATE["error"]

    is_audio = mode == "mp3"
    if is_audio:
        bitrate = quality or "192"
        max_height = None
    else:
        bitrate = "192"
        try:
            max_height = int(quality) if quality else None
        except ValueError:
            max_height = None

    def on_done(status: str) -> None:
        with STATE_LOCK:
            STATE["status"] = "success" if status == "success" else "cancelled"

    def on_error(message: str) -> None:
        with STATE_LOCK:
            STATE["status"] = "error"
            STATE["error"] = message

    WORKER = DownloadWorker(
        url=url,
        out_dir=Path(output).expanduser(),
        is_audio=is_audio,
        max_height=max_height,
        mp3_bitrate=bitrate,
        ffmpeg_dir=ffmpeg_dir,
        on_progress=_set_progress,
        on_log=_add_log,
        on_done=on_done,
        on_error=on_error,
    )
    WORKER.start()
    return True, "Download iniciado."


def _cancel() -> None:
    if WORKER is not None and WORKER.is_alive():
        WORKER.cancel()
        _add_log("Cancelamento solicitado...")


def _state_payload(since: int) -> dict[str, Any]:
    with STATE_LOCK:
        logs = [entry for entry in STATE["logs"] if entry["id"] > since]
        return {
            "status": STATE["status"],
            "progress": STATE["progress"],
            "title": STATE["title"],
            "error": STATE["error"],
            "logs": logs,
            "output": STATE["output"],
            "busy": WORKER is not None and WORKER.is_alive(),
        }


PAGE = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Video Baixador</title>
<style>
  :root { color-scheme: dark; --bg:#0f1115; --card:#181b22; --line:#2a2f3a;
          --text:#eef1f6; --muted:#98a0ae; --accent:#3b82f6; --ok:#3fa96b; --err:#e06c6c; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
         padding:16px; padding-bottom:env(safe-area-inset-bottom); }
  h1 { font-size:22px; margin:8px 0 2px; }
  p.sub { color:var(--muted); font-size:13px; margin:0 0 16px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:14px;
          padding:14px; margin-bottom:12px; }
  label { display:block; font-size:13px; font-weight:600; margin:10px 0 6px; }
  input, select { width:100%; padding:12px; border-radius:10px; border:1px solid var(--line);
                  background:#101319; color:var(--text); font-size:16px; }
  .row { display:flex; gap:8px; }
  .row > * { flex:1; }
  button { border:0; border-radius:10px; padding:13px 16px; font-size:15px;
           font-weight:600; color:#fff; background:var(--accent); width:100%; margin-top:12px; }
  button.secondary { background:transparent; border:1px solid var(--line); }
  button:disabled { opacity:.45; }
  .bar { height:10px; background:#101319; border-radius:6px; overflow:hidden; margin-top:12px; }
  .bar > div { height:100%; width:0%; background:var(--accent); transition:width .25s; }
  .status { display:flex; justify-content:space-between; font-size:13px; color:var(--muted); margin-top:8px; }
  #title { font-weight:600; color:var(--text); font-size:14px; margin-top:10px;
           overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  pre#log { background:#101319; border-radius:10px; padding:10px; height:130px; overflow:auto;
            font-size:12px; color:var(--muted); white-space:pre-wrap; margin:0; }
  .ok { color:var(--ok); } .err { color:var(--err); }
</style>
</head>
<body>
  <h1>Video Baixador</h1>
  <p class="sub">Baixe vídeos em MP4 ou áudios em MP3</p>

  <div class="card">
    <label for="url">Link do vídeo</label>
    <input id="url" inputmode="url" placeholder="https://..." autocomplete="off">
    <div class="row">
      <div>
        <label for="mode">Formato</label>
        <select id="mode">
          <option value="mp4">MP4 (vídeo)</option>
          <option value="mp3">MP3 (áudio)</option>
        </select>
      </div>
      <div>
        <label for="quality">Qualidade</label>
        <select id="quality"></select>
      </div>
    </div>
    <button id="go">Baixar</button>
  </div>

  <div class="card">
    <div id="title">Nenhum download em andamento</div>
    <div class="bar"><div id="fill"></div></div>
    <div class="status"><span id="percent">0%</span><span id="detail">Aguardando…</span></div>
    <button id="cancel" class="secondary" disabled>Cancelar</button>
  </div>

  <div class="card">
    <pre id="log"></pre>
  </div>

<script>
const $ = (id) => document.getElementById(id);
const MP4 = ["Melhor disponível","1080","720","480","360"];
const MP3 = ["320","192","128","64"];
let lastLog = 0, polling = null;

function fillQualities() {
  const audio = $("mode").value === "mp3";
  $("quality").innerHTML = "";
  (audio ? MP3 : MP4).forEach((q, i) => {
    const o = document.createElement("option");
    o.value = audio ? q : (q === "Melhor disponível" ? "" : q);
    o.textContent = audio ? q + " kbps" : q;
    if (i === 0) o.selected = true;
    $("quality").appendChild(o);
  });
}
$("mode").addEventListener("change", fillQualities);
fillQualities();

function addLog(text) {
  const el = $("log");
  el.textContent += text + "\\n";
  el.scrollTop = el.scrollHeight;
}

async function poll() {
  try {
    const res = await fetch("/api/state?since=" + lastLog);
    const data = await res.json();
    data.logs.forEach(l => { lastLog = Math.max(lastLog, l.id); addLog(l.text); });
    const p = data.progress || {};
    const percent = p.percent || 0;
    $("fill").style.width = Math.min(percent, 100) + "%";
    $("percent").textContent = Math.round(percent) + "%";
    if (p.title) $("title").textContent = p.title;
    if (data.status === "running") {
      let detail = "Baixando…";
      if (p.status === "processing") detail = "Processando…";
      else if (p.speed) detail = (p.speed/1048576).toFixed(1) + " MB/s";
      $("detail").textContent = detail;
    }
    if (data.status === "success") { $("detail").textContent = "Concluído ✓"; $("detail").className = "ok"; }
    if (data.status === "cancelled") { $("detail").textContent = "Cancelado"; }
    if (data.status === "error") {
      $("detail").textContent = "Erro";
      if (data.error && !$("log").textContent.includes(data.error)) addLog("Erro: " + data.error);
    }
    const busy = data.busy || data.status === "running";
    $("go").disabled = busy;
    $("cancel").disabled = !busy;
    if (!busy && polling) { clearInterval(polling); polling = null; }
  } catch (e) { /* rede caiu; tenta de novo */ }
}

$("go").addEventListener("click", async () => {
  const url = $("url").value.trim();
  if (!url) { $("url").focus(); return; }
  const body = {
    url,
    mode: $("mode").value,
    quality: $("quality").value,
  };
  const res = await fetch("/api/download", { method:"POST", headers:{"Content-Type":"application/json"},
                                             body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) { addLog("Erro: " + data.error); return; }
  $("title").textContent = "Preparando…";
  $("percent").textContent = "0%";
  $("fill").style.width = "0%";
  $("detail").textContent = "Iniciando…";
  $("detail").className = "";
  $("go").disabled = true;
  $("cancel").disabled = false;
  if (!polling) polling = setInterval(poll, 800);
});

$("cancel").addEventListener("click", () => fetch("/api/cancel", { method:"POST" }));

poll();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "VideoBaixador/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # silencia o log padrao

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict[str, Any]) -> None:
        self._send(code, json.dumps(payload).encode("utf-8"), "application/json")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif parsed.path == "/api/state":
            since = int((parse_qs(parsed.query).get("since") or ["0"])[0] or 0)
            self._json(200, _state_payload(since))
        elif parsed.path == "/api/health":
            self._json(200, {"ok": True})
        else:
            self._json(404, {"error": "não encontrado"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/cancel":
            _cancel()
            self._json(200, {"ok": True})
            return
        if parsed.path != "/api/download":
            self._json(404, {"error": "não encontrado"})
            return

        length = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self._json(400, {"error": "JSON inválido"})
            return

        url = str(data.get("url") or "").strip()
        if not url:
            self._json(400, {"error": "Informe um link"})
            return
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        mode = "mp3" if data.get("mode") == "mp3" else "mp4"
        quality = str(data.get("quality") or "")

        with STATE_LOCK:
            output = STATE["output"]
        ok, message = _start(url, mode, quality, output)
        self._json(200 if ok else 409, {"ok": ok, "message": message,
                                       **({} if ok else {"error": message})})


def _local_ip() -> str:
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Interface web do Video Baixador.")
    parser.add_argument("--host", default="127.0.0.1", help="endereço de escuta")
    parser.add_argument("--port", type=int, default=8080, help="porta")
    parser.add_argument(
        "-o",
        "--output",
        default=str(Path.home() / "Downloads"),
        help="pasta de destino dos downloads",
    )
    args = parser.parse_args(argv)

    STATE["output"] = args.output
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Video Baixador (web) em http://127.0.0.1:{args.port}")
    if args.host not in {"127.0.0.1", "localhost"}:
        print(f"Na rede local: http://{_local_ip()}:{args.port}")
    print("Destino:", args.output)
    print("Ctrl+C para encerrar.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando...")
    finally:
        server.server_close()
        _cancel()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
