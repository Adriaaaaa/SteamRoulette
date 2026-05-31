"""Steam Roulette — Pick a random game from your Steam library."""

import sys
import traceback
import logging


def main():
    import os
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "steamroulette.log")
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_path, encoding="utf-8"),
        ],
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)

    try:
        from gui import SteamRouletteApp

        app = SteamRouletteApp()
        app.run()
    except Exception:
        # Show errors in a messagebox (useful when launched via pythonw / .pyw)
        try:
            import tkinter.messagebox as mb

            mb.showerror(
                "Steam Roulette — Erreur",
                f"Erreur au démarrage :\n\n{traceback.format_exc()}",
            )
        except Exception:
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
