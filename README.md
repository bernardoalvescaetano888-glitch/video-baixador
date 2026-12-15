# Video Baixador

Aplicativo em **Python + CustomTkinter** para baixar vídeos em **MP4** ou áudios em **MP3** a partir de um link, usando **yt-dlp** e **FFmpeg**.

Interface desktop, modo terminal e interface web para celular.

## Recursos

- Interface moderna em CustomTkinter (tema escuro)
- Download em MP4 (melhor qualidade, 1080p, 720p, 480p, 360p)
- Extração de áudio em MP3 (320, 192, 128, 64 kbps)
- Barra de progresso com porcentagem, velocidade, tamanho e tempo restante
- Cancelamento de download em andamento
- Pasta de destino configurável e lembrada entre sessões
- Atualização do yt-dlp pela própria interface
- Instalação/atualização do FFmpeg com um clique (Windows e Linux)
- Registro (log) detalhado
- Modo terminal (`--cli`) e interface web responsiva (`--web`) para celular
- Builds automáticos para Windows x64, Linux x64 e Linux ARM64

## Plataformas

| Plataforma | Interface gráfica | CLI / web |
| --- | --- | --- |
| Windows x64 | ✅ (instalador EXE) | ✅ |
| Windows ARM64 | ✅ (executa o build x64 emulado) | ✅ |
| Linux x64 | ✅ | ✅ |
| Linux ARM64 (Raspberry Pi etc.) | ✅ | ✅ |
| macOS | ✅ pelo código-fonte | ✅ |
| Android | ✅ APK (Kivy, MP4/M4A) | ✅ Termux |
| iOS | ❌ | ❌ |

No Android o app desktop (CustomTkinter/Tk) não roda. Existem duas opções: o **APK** com interface Kivy ou o modo **web/CLI** pelo Termux (veja abaixo).

## Instalação

### Windows (instalador EXE)

Baixe `VideoBaixador-Setup-<versao>-x64.exe` na página de [Releases](https://github.com/bernardoalvescaetano888-glitch/video-baixador/releases) e execute. O instalador cria atalhos no menu Iniciar e na área de trabalho.

Na primeira execução, abra a aba **Motor & Atualizações** e clique em **Baixar / Atualizar FFmpeg** caso o FFmpeg não esteja instalado.

### Android (APK)

Baixe `videobaixador-<versao>-arm64-v8a-debug.apk` em [Releases](https://github.com/bernardoalvescaetano888-glitch/video-baixador/releases) e instale (é preciso permitir "instalar apps desconhecidos").

O APK usa uma interface própria em Kivy e embute o yt-dlp. Limitações em relação ao app desktop:

- Sem FFmpeg no APK: o vídeo é salvo em MP4 (arquivo único) e o áudio em **M4A** (não MP3).
- O arquivo é enviado para a pasta **Downloads** do Android (ou fica na pasta do app se o Android bloquear).

O APK é gerado pelo workflow [`android.yml`](.github/workflows/android.yml) (Buildozer + python-for-android) e anexado às releases.

### Linux (x64 ou ARM64)

Baixe o `.tar.gz` correspondente à sua arquitetura em [Releases](https://github.com/bernardoalvescaetano888-glitch/video-baixador/releases), extraia e rode:

```bash
tar -xzf VideoBaixador-linux-arm64.tar.gz -C VideoBaixador
cd VideoBaixador
./install-linux.sh
```

Depois procure **Video Baixador** no menu de aplicativos. O pacote também funciona sem instalar: `./VideoBaixador`.

### A partir do código-fonte

```bash
git clone https://github.com/bernardoalvescaetano888-glitch/video-baixador
cd video-baixador
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

No Windows também há os atalhos `install.bat` e `run.bat`.

## Uso

### Interface gráfica

```bash
python main.py
```

1. Cole o link (botão **Colar**).
2. Escolha **MP4** ou **MP3** e a qualidade.
3. Escolha a pasta de destino.
4. Clique em **Baixar**.

### Terminal (CLI)

```bash
python main.py --cli "https://exemplo.com/video"          # MP4 na melhor qualidade
python main.py --cli "https://exemplo.com/video" -a       # MP3 192 kbps
python main.py --cli "https://exemplo.com/video" -a -q 320
python main.py --cli "https://exemplo.com/video" -q 720 -o ~/Videos
```

Alternativa: `python -m app.cli ...`.

### Interface web (celular / rede local)

```bash
python main.py --web                    # http://127.0.0.1:8080
python main.py --web --host 0.0.0.0      # acessível na rede local
python main.py --web -o ~/Downloads
```

A página é responsiva e funciona no navegador do celular.

## Celular (Android com Termux)

1. Instale o [Termux](https://termux.dev).
2. No Termux:

```bash
pkg update && pkg upgrade
pkg install python ffmpeg git
pip install yt-dlp
git clone https://github.com/bernardoalvescaetano888-glitch/video-baixador
cd video-baixador
```

3. Interface web no próprio celular:

```bash
python main.py --web
```

Abra `http://127.0.0.1:8080` no navegador do aparelho.

4. Ou direto no terminal:

```bash
python main.py --cli "https://..." -a -q 192
```

Para salvar na pasta compartilhada do celular, rode `termux-setup-storage` uma vez e use `-o /sdcard/Download`.

> A interface CustomTkinter não roda no Android; no celular use o APK, ou os modos `--web` / `--cli` no Termux.

## FFmpeg

Necessário para juntar vídeo + áudio e converter para MP3.

- **Windows/Linux**: instale pela aba **Motor & Atualizações** (o app baixa e extrai automaticamente em `bin/` ou na pasta de dados do usuário).
- **Linux**: também funciona `sudo apt install ffmpeg`.
- **Termux**: `pkg install ffmpeg`.
- **macOS**: `brew install ffmpeg`.

## Atualizações do motor

O **yt-dlp** muda com frequência porque os sites mudam. Use o botão **Atualizar yt-dlp** na aba do motor ou:

```bash
pip install -U yt-dlp
```

Em versões empacotadas (EXE), atualize baixando a release mais recente no GitHub.

## Configuração

Preferências ficam em:

- Windows: `%APPDATA%\VideoBaixador\config.json`
- Linux: `~/.config/VideoBaixador/config.json`
- macOS: `~/Library/Application Support/VideoBaixador/config.json`

## Build

### EXE do Windows

```bat
pip install -r requirements-dev.txt
pyinstaller --noconfirm VideoBaixador.spec
```

Isso gera `dist\VideoBaixador.exe`. Para o instalador, instale o [Inno Setup 6](https://jrsoftware.org/isinfo.php) e rode:

```bat
iscc installer.iss
```

O instalador sai em `dist\VideoBaixador-Setup-<versao>-x64.exe`.

### Linux

```bash
pip install -r requirements-dev.txt
pyinstaller --noconfirm VideoBaixador.spec
```

O binário sai em `dist/VideoBaixador`.

### CI/CD

O workflow [`.github/workflows/build.yml`](.github/workflows/build.yml) gera:

- Windows x64: EXE + instalador Inno Setup
- Linux x64 e Linux ARM64: binário PyInstaller empacotado em `.tar.gz`

O workflow [`.github/workflows/android.yml`](.github/workflows/android.yml) gera o APK Android com Buildozer (ou use `workflow_dispatch` para compilar sob demanda).

Empurrando uma tag `v*` os artefatos são publicados automaticamente em Releases:

```bash
git tag v1.1.0
git push origin v1.1.0
```

## Estrutura

```
VideoBaixador/
├── main.py                  # ponto de entrada (GUI, --cli, --web)
├── app/
│   ├── ui.py                # interface CustomTkinter
│   ├── downloader.py        # download com yt-dlp (thread + callbacks)
│   ├── engine.py            # atualização do yt-dlp e instalação do FFmpeg
│   ├── cli.py               # modo terminal
│   ├── web.py               # interface web responsiva
│   ├── config.py            # preferências persistidas
│   └── utils.py             # formatação de tamanho/tempo
├── tests/                   # testes com unittest
├── mobile/                  # app Android (Kivy + Buildozer)
│   ├── main.py
│   └── buildozer.spec
├── tools/make_icon.py       # gera assets/icon.png e icon.ico
├── packaging/              # .desktop e instalador Linux
├── assets/                  # ícones
├── VideoBaixador.spec       # receita PyInstaller
├── installer.iss            # instalador Inno Setup (Windows)
├── requirements.txt
├── requirements-dev.txt
└── .github/workflows/build.yml
```

## Testes

```bash
python -m unittest discover -s tests -v
```

## Licença

[MIT](LICENSE).

## Aviso

Use apenas para conteúdo próprio, de domínio público ou com permissão. Respeite os termos de serviço dos sites e as leis de direitos autorais da sua região.
