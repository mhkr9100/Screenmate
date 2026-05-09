"""
screenmate v0.0.1 — replayer

Replays a recorded workflow.json. Single keys + clicks only — no Ctrl/Alt/Shift combos yet.

Usage:
    python replayer.py <workflow_name> [speed]

    speed = 1.0 (real time, default), 2.0 = twice as fast, 0.5 = half speed.

Failsafe: move mouse to top-left corner of the screen to abort mid-replay.

Example:
    python replayer.py notepad_demo
    python replayer.py notepad_demo 2.0
"""

import json
import sys
import time
from pathlib import Path

# Match the recorder's DPI awareness so coordinates line up.
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

import pyautogui


pyautogui.PAUSE = 0.05
pyautogui.FAILSAFE = True  # move to (0,0) to abort

# pynput key names -> pyautogui key names
SPECIAL_KEY_MAP = {
    "space": "space",
    "enter": "enter",
    "tab": "tab",
    "backspace": "backspace",
    "delete": "delete",
    "esc": "esc",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "home": "home", "end": "end",
    "page_up": "pageup", "page_down": "pagedown",
}

# Modifier keys we deliberately skip in v0.0.1
MODIFIERS = {
    "ctrl_l", "ctrl_r", "shift", "shift_l", "shift_r",
    "alt_l", "alt_r", "alt_gr", "cmd", "cmd_l", "cmd_r",
}


def main():
    if len(sys.argv) < 2:
        print("usage: python replayer.py <workflow_name> [speed]")
        sys.exit(1)

    name = sys.argv[1]
    speed = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0

    path = Path(__file__).parent / "workflows" / name / "workflow.json"
    if not path.exists():
        print(f"workflow not found: {path}")
        sys.exit(1)

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    events = data["events"]
    print(f"Replaying '{name}' — {len(events)} events at {speed}x speed.")
    print("Switch to your target app NOW. Move mouse to top-left to ABORT.")
    for i in range(3, 0, -1):
        print(f"  starting in {i}...")
        time.sleep(1)
    print("REPLAYING.\n")

    last_t = 0.0
    skipped = 0

    for i, e in enumerate(events):
        # Sleep to respect original timing (capped to keep things sane).
        gap = max(0.0, (e["t"] - last_t)) / speed
        gap = min(gap, 5.0)
        time.sleep(gap)
        last_t = e["t"]

        if e["kind"] == "click":
            pyautogui.click(e["x"], e["y"], button=e["button"])
            print(f"  [{i:>3}] click ({e['x']},{e['y']}) {e['button']}")

        elif e["kind"] == "key":
            k = e["key"]
            if k in MODIFIERS:
                skipped += 1
                print(f"  [{i:>3}] SKIP modifier <{k}>  (v0.0.1 doesn't replay combos)")
                continue
            if len(k) == 1:
                pyautogui.write(k)
                print(f"  [{i:>3}] type  '{k}'")
            else:
                mapped = SPECIAL_KEY_MAP.get(k)
                if mapped:
                    pyautogui.press(mapped)
                    print(f"  [{i:>3}] press <{mapped}>")
                else:
                    skipped += 1
                    print(f"  [{i:>3}] SKIP unknown key <{k}>")

    print()
    print(f"Done. {len(events)} events processed, {skipped} skipped.")


if __name__ == "__main__":
    main()
