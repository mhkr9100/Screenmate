"""Hands — deterministic mouse + keyboard actuation.

Wraps pyautogui with:
  - a single approval/dry-run gate every action passes through,
  - small ergonomic helpers (`type_text`, `hotkey`, `click_at`),
  - a panic abort (move mouse to top-left corner — pyautogui's failsafe).

Vision-based locating (`click_image`) is provided as an *optional* helper that
falls back to a vision LLM resolver supplied by the caller.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Literal

from screenmate._platform import ensure_dpi_awareness

MouseButton = Literal["left", "right", "middle"]


def _pg():
    """Lazy-load pyautogui.

    pyautogui needs a display (and, on Linux, tkinter) at import time.
    Deferring the import lets `import screenmate` and dry-run replays work
    in headless / CI environments.
    """
    ensure_dpi_awareness()
    try:
        import pyautogui as _p
    except SystemExit as exc:
        # On Linux, pyautogui's MouseInfo dependency calls sys.exit() at
        # import time when tkinter is missing, which would otherwise kill
        # the host process with nothing but a one-line note on stdout.
        raise RuntimeError(
            "pyautogui could not be imported because tkinter is missing. "
            "On Debian/Ubuntu: sudo apt-get install python3-tk python3-dev"
        ) from exc

    _p.FAILSAFE = True
    _p.PAUSE = 0.05
    return _p


@dataclass
class Action:
    """A single recorded/replayable action."""

    kind: str
    args: dict


class Hands:
    """Drive the mouse and keyboard.

    Parameters
    ----------
    dry_run : bool
        If True, actions are logged but not executed. Useful for demos and tests.
    on_action : callable
        Optional hook fired before every action. Return False to skip.
        Signature: `(action: Action) -> bool | None`.
    default_delay : float
        Seconds to sleep after each action.
    """

    def __init__(
        self,
        dry_run: bool = False,
        on_action: Callable[[Action], bool | None] | None = None,
        default_delay: float = 0.05,
    ):
        self.dry_run = dry_run
        self.on_action = on_action
        self.default_delay = default_delay
        self._log: list[Action] = []

    @property
    def log(self) -> list[Action]:
        return list(self._log)

    def _do(self, action: Action, fn: Callable[[], None]) -> None:
        self._log.append(action)
        if self.on_action is not None:
            allow = self.on_action(action)
            if allow is False:
                return
        if not self.dry_run:
            fn()
            time.sleep(self.default_delay)

    def position(self) -> tuple[int, int]:
        x, y = _pg().position()
        return int(x), int(y)

    def size(self) -> tuple[int, int]:
        w, h = _pg().size()
        return int(w), int(h)

    def move(self, x: int, y: int, duration: float = 0.1) -> None:
        self._do(
            Action("move", {"x": x, "y": y, "duration": duration}),
            lambda: _pg().moveTo(x, y, duration=duration),
        )

    def click(
        self,
        x: int | None = None,
        y: int | None = None,
        button: MouseButton = "left",
        clicks: int = 1,
        interval: float = 0.05,
    ) -> None:
        self._do(
            Action(
                "click",
                {"x": x, "y": y, "button": button, "clicks": clicks, "interval": interval},
            ),
            lambda: _pg().click(
                x=x, y=y, button=button, clicks=clicks, interval=interval
            ),
        )

    def double_click(self, x: int | None = None, y: int | None = None) -> None:
        self.click(x=x, y=y, clicks=2, interval=0.08)

    def right_click(self, x: int | None = None, y: int | None = None) -> None:
        self.click(x=x, y=y, button="right")

    def drag(
        self,
        from_xy: tuple[int, int],
        to_xy: tuple[int, int],
        duration: float = 0.4,
        button: MouseButton = "left",
    ) -> None:
        fx, fy = from_xy
        tx, ty = to_xy

        def _go() -> None:
            p = _pg()
            p.moveTo(fx, fy)
            p.dragTo(tx, ty, duration=duration, button=button)

        self._do(
            Action("drag", {"from": [fx, fy], "to": [tx, ty], "duration": duration, "button": button}),
            _go,
        )

    def scroll(self, dy: int, x: int | None = None, y: int | None = None) -> None:
        self._do(
            Action("scroll", {"dy": dy, "x": x, "y": y}),
            lambda: _pg().scroll(dy, x=x, y=y),
        )

    def type_text(self, text: str, interval: float = 0.02) -> None:
        self._do(
            Action("type_text", {"text": text, "interval": interval}),
            lambda: _pg().typewrite(text, interval=interval),
        )

    def press(self, key: str, presses: int = 1, interval: float = 0.05) -> None:
        self._do(
            Action("press", {"key": key, "presses": presses, "interval": interval}),
            lambda: _pg().press(key, presses=presses, interval=interval),
        )

    def hotkey(self, *keys: str) -> None:
        self._do(
            Action("hotkey", {"keys": list(keys)}),
            lambda: _pg().hotkey(*keys),
        )

    def click_image(
        self,
        image_path: str,
        confidence: float = 0.85,
        button: MouseButton = "left",
    ) -> bool:
        """Locate `image_path` on screen via template matching and click its center.

        Returns True on success, False if not found. Pure pixel matching — no LLM.
        Useful for replaying skills against UI elements that don't move much.
        """
        try:
            p = _pg()
            box = p.locateOnScreen(image_path, confidence=confidence)
        except Exception:
            box = None
        if box is None:
            return False
        cx, cy = _pg().center(box)
        self.click(int(cx), int(cy), button=button)
        return True

    def replay(self, actions: list[Action]) -> None:
        """Replay a sequence of recorded actions in order."""
        for a in actions:
            self._dispatch(a)

    def _dispatch(self, a: Action) -> None:
        kind = a.kind
        args = a.args or {}
        if kind == "move":
            self.move(args["x"], args["y"], duration=args.get("duration", 0.1))
        elif kind == "click":
            self.click(
                x=args.get("x"),
                y=args.get("y"),
                button=args.get("button", "left"),
                clicks=args.get("clicks", 1),
                interval=args.get("interval", 0.05),
            )
        elif kind == "drag":
            self.drag(
                tuple(args["from"]),
                tuple(args["to"]),
                duration=args.get("duration", 0.4),
                button=args.get("button", "left"),
            )
        elif kind == "scroll":
            self.scroll(args["dy"], x=args.get("x"), y=args.get("y"))
        elif kind == "type_text":
            self.type_text(args["text"], interval=args.get("interval", 0.02))
        elif kind == "press":
            self.press(
                args["key"], presses=args.get("presses", 1), interval=args.get("interval", 0.05)
            )
        elif kind == "hotkey":
            self.hotkey(*args["keys"])
        else:
            raise ValueError(f"Unknown action kind: {kind}")
