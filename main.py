"""Launcher for Cosmic Cleanup.

The game implementation lives in the ``cosmic_cleanup`` package so the
project can be run either with ``python main.py`` or
``python -m cosmic_cleanup``.
"""

from cosmic_cleanup.game import main


if __name__ == "__main__":
    main()
