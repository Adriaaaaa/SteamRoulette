"""Steam Roulette — Pick a random game from your Steam library."""

import sys
import traceback
import logging


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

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
