"""Small OS-specific shims."""

from __future__ import annotations

import sys

_dpi_done = False


def ensure_dpi_awareness() -> None:
    """On Windows, make this process per-monitor DPI aware.

    Without it, on a display scaled to 125% / 150% the coordinates pynput
    records and the coordinates pyautogui clicks do not agree. No-op on
    other platforms and if awareness was already set.
    """
    global _dpi_done
    if _dpi_done or sys.platform != "win32":
        return
    _dpi_done = True
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_DPI_AWARE
    except Exception:
        pass
