"""
screenmate v0.0.1 — recorder

Captures mouse clicks and key presses on Windows, with a screenshot at every click.
Press ESC to stop recording.

Usage:
    python recorder.py <workflow_name>

Example:
    python recorder.py notepad_demo
"""

import json
import sys
import time
from pathlib import Path

# Make pyautogui + pynput agree on coordinates under Windows DPI scaling.
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
except Exception:
    pass

from pynput import mouse, keyboard
from PIL import ImageGrab


WORKFLOW_NAME = sys.argv[1] if len(sys.argv) > 1 else "demo"
OUT_DIR = Path(__file__).parent / "workflows" / WORKFLOW_NAME
KEYFRAME_DIR = OUT_DIR / "keyframes"
OUT_DIR.mkdir(parents=True, exist_ok=True)
KEYFRAME_DIR.mkdir(exist_ok=True)

events = []
start_time = None
recording = True


def now() -> float:
    return time.time() - start_time


def take_screenshot(idx: int) -> str:
    """Save a fullscreen PNG and return its relative path."""
    img = ImageGrab.grab(all_screens=True)
    rel = f"keyframes/{idx:04d}.png"
    img.save(OUT_DIR / rel)
    return rel


def key_to_str(key) -> str:
    """Normalize a pynput key to a string."""
    try:
        return key.char  # printable
    except AttributeError:
        return key.name  # special key (esc, enter, space, etc.)


def on_click(x, y, button, pressed):
    if not recording or not pressed:
        return
    idx = len([e for e in events if e["kind"] == "click"])
    shot = take_screenshot(idx)
    events.append({
        "kind": "click",
        "t": round(now(), 3),
        "x": int(x),
        "y": int(y),
        "button": button.name,  # 'left' / 'right' / 'middle'
        "screenshot": shot,
    })
    print(f"  [{now():6.2f}s] click ({x:>5},{y:>5}) {button.name}  -> {shot}")


def on_press(key):
    global recording
    if key == keyboard.Key.esc:
        recording = False
        print("\n[esc] stopping recording...")
        return False  # stop keyboard listener

    if not recording:
        return

    name = key_to_str(key)
    events.append({
        "kind": "key",
        "t": round(now(), 3),
        "key": name,
    })
    display = name if len(name) == 1 else f"<{name}>"
    print(f"  [{now():6.2f}s] key   {display}")


def main():
    global start_time

    print(f"Recording workflow: '{WORKFLOW_NAME}'")
    print(f"Output dir: {OUT_DIR}")
    print()
    print("Switch to your target app NOW.")
    for i in range(3, 0, -1):
        print(f"  starting in {i}...")
        time.sleep(1)
    print("RECORDING. Press ESC to stop.\n")

    start_time = time.time()

    mouse_listener = mouse.Listener(on_click=on_click)
    kb_listener = keyboard.Listener(on_press=on_press)
    mouse_listener.start()
    kb_listener.start()
    kb_listener.join()  # blocks until ESC
    mouse_listener.stop()

    out_file = OUT_DIR / "workflow.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({
            "name": WORKFLOW_NAME,
            "version": "0.0.1",
            "duration": round(now(), 3),
            "events": events,
        }, f, indent=2)

    print()
    print(f"Saved {len(events)} events to {out_file}")
    print(f"Keyframes in {KEYFRAME_DIR}")


if __name__ == "__main__":
    main()
