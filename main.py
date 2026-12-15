import sys


def main() -> None:
    # Modos que nao precisam de interface grafica (uteis no celular/Termux).
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from app.cli import main as cli_main

        raise SystemExit(cli_main(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--web":
        from app.web import main as web_main

        raise SystemExit(web_main(sys.argv[2:]))

    from app.ui import VideoBaixadorApp

    app = VideoBaixadorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
