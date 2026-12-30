"""PyInstaller windowed entry point for Cyrrus.exe (`cyrrus app`)."""
from __future__ import annotations

import sys

from cyrrus.cli import main

if __name__ == "__main__":
    main(["app", *sys.argv[1:]])
