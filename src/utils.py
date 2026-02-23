"""Utility helpers for p7m2pdf."""

import os
import sys


def resource_path(relative: str) -> str:
    """Resolve path to a bundled resource, works both from source and PyInstaller bundle."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), relative)
