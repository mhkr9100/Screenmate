"""Ears — OS-level input event hooks.

This is the cheap, deterministic alternative to "watching the screen". The OS
already knows every click and keystroke; we just subscribe via pynput.
Used by the recorder to capture ground-truth user actions when learning a skill.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Literal

from screenmate._platform import ensure_dpi_awareness

EventKind = Literal[
    "mouse_move", "mouse_click", "mouse_scroll", "key_press", "key_release"
]


@dataclass
class InputEvent:
    """A single low-level user input event."""

    kind: EventKind
    timestamp: float
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "timestamp": self.timestamp, "data": self.data}

    @classmethod
    def from_dict(cls, d: dict) -> "InputEvent":
        return cls(kind=d["kind"], timestamp=d["timestamp"], data=d.get("data", {}))


class Ears:
    """Listen to global mouse + keyboard events.

    Examples
    --------
    >>> ears = Ears()
    >>> ears.start()
    >>> ...  # user does stuff
    >>> events = ears.stop()  # returns the captured trace

    Or stream them:

    >>> ears = Ears(on_event=lambda e: print(e.kind))
    >>> ears.start()

    Notes
    -----
    On macOS this requires the host process to have **Input Monitoring** and
    **Accessibility** permission (System Settings → Privacy & Security).
    Without them, `pynput` silently sees no events.
    """

    def __init__(
        self,
        on_event: Callable[[InputEvent], None] | None = None,
        capture_moves: bool = False,
        move_throttle_ms: int = 100,
    ):
        self.on_event = on_event
        self.capture_moves = capture_moves
        self.move_throttle_ms = move_throttle_ms
        self._events: list[InputEvent] = []
        self._lock = threading.Lock()
        self._mouse_listener = None
        self._kb_listener = None
        self._last_move_ts = 0.0
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._events.clear()
        self._running = True
        ensure_dpi_awareness()

        from pynput import keyboard, mouse

        self._mouse_listener = mouse.Listener(
            on_move=self._on_move if self.capture_moves else None,
            on_click=self._on_click,
            on_scroll=self._on_scroll,
        )
        self._kb_listener = keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release
        )
        self._mouse_listener.start()
        self._kb_listener.start()

    def stop(self) -> list[InputEvent]:
        if not self._running:
            return list(self._events)
        self._running = False
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None
        if self._kb_listener:
            self._kb_listener.stop()
            self._kb_listener = None
        with self._lock:
            return list(self._events)

    @property
    def events(self) -> list[InputEvent]:
        with self._lock:
            return list(self._events)

    def _emit(self, ev: InputEvent) -> None:
        with self._lock:
            self._events.append(ev)
        if self.on_event is not None:
            try:
                self.on_event(ev)
            except Exception:
                pass

    def _on_move(self, x, y) -> None:
        now = time.time()
        if (now - self._last_move_ts) * 1000 < self.move_throttle_ms:
            return
        self._last_move_ts = now
        self._emit(InputEvent("mouse_move", now, {"x": int(x), "y": int(y)}))

    def _on_click(self, x, y, button, pressed) -> None:
        if not pressed:
            return
        self._emit(
            InputEvent(
                "mouse_click",
                time.time(),
                {"x": int(x), "y": int(y), "button": str(button).split(".")[-1]},
            )
        )

    def _on_scroll(self, x, y, dx, dy) -> None:
        self._emit(
            InputEvent(
                "mouse_scroll",
                time.time(),
                {"x": int(x), "y": int(y), "dx": int(dx), "dy": int(dy)},
            )
        )

    def _on_press(self, key) -> None:
        self._emit(
            InputEvent("key_press", time.time(), {"key": _key_to_str(key)})
        )

    def _on_release(self, key) -> None:
        self._emit(
            InputEvent("key_release", time.time(), {"key": _key_to_str(key)})
        )


def _key_to_str(key) -> str:
    char = getattr(key, "char", None)
    if char is not None:
        return char
    # Special keys ("Key.enter") and keys with no character (dead keys,
    # some media keys: "<269025043>").
    return str(key).replace("Key.", "")
