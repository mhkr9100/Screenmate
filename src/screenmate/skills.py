"""Skills — record human workflows, save them, replay them.

The macro idea, generalized:

    1. Recorder.start()           # Ears (OS hooks) + a few keyframes from Eyes
    2. ...user does the workflow...
    3. skill = Recorder.stop("mark_attendance")
    4. SkillStore().save(skill)
    5. # later, from any agent:
    6. Replayer().replay(SkillStore().load("mark_attendance"))

A `Skill` is portable JSON: deterministic input events plus optional vision
keyframes that a vision LLM can use to "re-locate" a button if the layout
shifted between recording and replay.
"""

from __future__ import annotations

import base64
import io
import json
import sys
import time
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from screenmate.ears import Ears, InputEvent
from screenmate.eyes import Eyes
from screenmate.hands import Action, Hands

DEFAULT_STORE_DIR = Path.home() / ".screenmate" / "skills"

# pynput reports modifier keys by side ("ctrl_l", "shift_r", ...); pyautogui
# wants one name per modifier.
_MODIFIERS = {
    "ctrl": "ctrl", "ctrl_l": "ctrl", "ctrl_r": "ctrl",
    "alt": "alt", "alt_l": "alt", "alt_r": "alt", "alt_gr": "altright",
    "shift": "shift", "shift_l": "shift", "shift_r": "shift",
    "cmd": "cmd", "cmd_l": "cmd", "cmd_r": "cmd",
}

# pynput key names that pyautogui spells differently. Anything not listed
# (enter, tab, esc, f1, up, home, ...) is the same in both.
_KEY_NAMES = {
    "page_up": "pageup",
    "page_down": "pagedown",
    "caps_lock": "capslock",
    "num_lock": "numlock",
    "scroll_lock": "scrolllock",
    "print_screen": "printscreen",
    "menu": "apps",
    "media_volume_up": "volumeup",
    "media_volume_down": "volumedown",
    "media_volume_mute": "volumemute",
    "media_play_pause": "playpause",
    "media_next": "nexttrack",
    "media_previous": "prevtrack",
}


def _pyautogui_key(name: str) -> str:
    """Translate a recorded (pynput) key name into the pyautogui spelling."""
    if name in _MODIFIERS:
        name = _MODIFIERS[name]
        if name == "cmd":
            return "command" if sys.platform == "darwin" else "win"
        return name
    return _KEY_NAMES.get(name, name)


@dataclass
class Keyframe:
    """A screen snapshot captured during recording, anchored to an event index."""

    event_index: int
    timestamp: float
    image_b64: str
    width: int
    height: int


@dataclass
class Skill:
    """A learned, replayable workflow."""

    name: str
    description: str = ""
    parameters: dict[str, str] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    keyframes: list[dict] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Skill":
        return cls(**d)

    def to_actions(self) -> list[Action]:
        """Compile recorded raw input events into a sequence of Hands actions.

        - Runs of plain printable characters collapse into one `type_text`.
        - A key pressed while Ctrl / Alt / Cmd is held becomes a `hotkey`
          (so a recorded Ctrl+S replays as Ctrl+S, not "Ctrl, then s").
        - Other non-printable keys become individual `press` actions, with
          key names translated from pynput's spelling to pyautogui's.
        """
        return [action for action, _, _ in self._compile()]

    def _compile(self) -> list[tuple[Action, int, float]]:
        """Like `to_actions`, but each action also carries the index and
        timestamp of the event it starts at, so the Replayer can keep the
        original pacing and match keyframes to clicks."""
        out: list[tuple[Action, int, float]] = []
        buf: list[str] = []
        buf_start: tuple[int, float] = (0, 0.0)
        held: list[str] = []  # modifiers currently down, in press order
        used: set[str] = set()  # held modifiers that took part in a combo

        def flush_text() -> None:
            if buf:
                action = Action("type_text", {"text": "".join(buf), "interval": 0.02})
                out.append((action, *buf_start))
                buf.clear()

        for idx, ev_dict in enumerate(self.events):
            ev = InputEvent.from_dict(ev_dict)
            ts = float(ev.timestamp or 0.0)
            if ev.kind == "mouse_click":
                flush_text()
                action = Action(
                    "click",
                    {
                        "x": ev.data["x"],
                        "y": ev.data["y"],
                        "button": ev.data.get("button", "left"),
                        "clicks": 1,
                    },
                )
                out.append((action, idx, ts))
            elif ev.kind == "mouse_scroll":
                flush_text()
                action = Action(
                    "scroll",
                    {"dy": ev.data.get("dy", 0), "x": ev.data.get("x"), "y": ev.data.get("y")},
                )
                out.append((action, idx, ts))
            elif ev.kind == "key_press":
                key = ev.data.get("key")
                if not isinstance(key, str) or not key:
                    continue
                if key in _MODIFIERS:
                    mod = _pyautogui_key(key)
                    if mod not in held:  # ignore OS auto-repeat
                        held.append(mod)
                        used.discard(mod)
                    continue
                if any(m != "shift" for m in held):
                    # With Ctrl held, some platforms report the control
                    # character (Ctrl+S -> "\x13") instead of the letter.
                    if len(key) == 1 and ord(key) < 32:
                        key = chr(ord(key) + 96)
                    flush_text()
                    name = key.lower() if len(key) == 1 else _pyautogui_key(key)
                    out.append((Action("hotkey", {"keys": [*held, name]}), idx, ts))
                elif len(key) == 1 and key.isprintable():
                    # Shift is already baked into the character ("A", "!").
                    if not buf:
                        buf_start = (idx, ts)
                    buf.append(key)
                else:
                    flush_text()
                    name = _pyautogui_key(key)
                    if "shift" in held:
                        out.append((Action("hotkey", {"keys": ["shift", name]}), idx, ts))
                    else:
                        out.append((Action("press", {"key": name}), idx, ts))
                used.update(held)
            elif ev.kind == "key_release":
                key = ev.data.get("key")
                if isinstance(key, str) and key in _MODIFIERS:
                    mod = _pyautogui_key(key)
                    if mod in held:
                        held.remove(mod)
                        if mod not in used and mod != "shift":
                            # Tapped on its own (e.g. the Windows key).
                            flush_text()
                            out.append((Action("press", {"key": mod}), idx, ts))
            # mouse_move events are not replayed.

        flush_text()
        return out


class Recorder:
    """Capture a workflow: low-level events from Ears + sparse keyframes from Eyes."""

    def __init__(
        self,
        keyframe_on: tuple[str, ...] = ("mouse_click",),
        eyes: Eyes | None = None,
    ):
        self.keyframe_on = keyframe_on
        self.eyes = eyes or Eyes()
        self._ears: Ears | None = None
        self._keyframes: list[Keyframe] = []
        self._event_count = 0
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._keyframes.clear()
        self._event_count = 0
        self._running = True
        self._ears = Ears(on_event=self._on_event, capture_moves=False)
        self._ears.start()

    def _on_event(self, ev: InputEvent) -> None:
        self._event_count += 1
        if ev.kind in self.keyframe_on:
            try:
                frame = self.eyes.capture()
                self._keyframes.append(
                    Keyframe(
                        event_index=self._event_count - 1,
                        timestamp=ev.timestamp,
                        image_b64=frame.to_base64_jpeg(quality=70, max_width=1024),
                        width=frame.width,
                        height=frame.height,
                    )
                )
            except Exception:
                pass

    def stop(self, name: str, description: str = "") -> Skill:
        if not self._running or self._ears is None:
            raise RuntimeError("Recorder is not running")
        events = self._ears.stop()
        self._running = False
        return Skill(
            name=name,
            description=description,
            events=[e.to_dict() for e in events],
            keyframes=[asdict(k) for k in self._keyframes],
        )


class Replayer:
    """Replay a Skill via Hands.

    `vision_resolver` is an optional callable that re-locates a click target
    when the screen has changed since recording. Signature:

        resolver(keyframe_image_b64: str, live_image_b64: str,
                 original_xy: tuple[int, int]) -> tuple[int, int] | None

    Return None to use the original coordinates as-is. Plug any vision LLM
    in here (Claude, GPT-4o, Gemini) — screenmate stays model-agnostic.
    """

    def __init__(
        self,
        hands: Hands | None = None,
        eyes: Eyes | None = None,
        vision_resolver: Callable[[str, str, tuple[int, int]], tuple[int, int] | None] | None = None,
        adapt_clicks: bool = False,
        max_gap: float = 5.0,
    ):
        self.hands = hands or Hands()
        self.eyes = eyes or Eyes()
        self.vision_resolver = vision_resolver
        self.adapt_clicks = adapt_clicks
        self.max_gap = max_gap

    def replay(self, skill: Skill, speed: float = 1.0) -> None:
        """Replay `skill`, keeping the recorded pauses between actions.

        Pauses are divided by `speed` and capped at `max_gap` seconds, so a
        coffee break in the middle of a recording does not replay as one.
        A dry-run `Hands` replays without waiting.
        """
        speed = max(speed, 0.01)
        keyframes_by_event: dict[int, dict] = {}
        if self.adapt_clicks and self.vision_resolver is not None:
            for kf in skill.keyframes:
                keyframes_by_event[kf["event_index"]] = kf

        prev_ts: float | None = None
        prev_start = time.monotonic()
        for action, event_index, ts in skill._compile():
            if prev_ts is not None and not self.hands.dry_run:
                gap = min(max(ts - prev_ts, 0.0), self.max_gap) / speed
                # The previous action (e.g. typing a sentence) already used
                # up part of the recorded gap.
                wait = gap - (time.monotonic() - prev_start)
                if wait > 0:
                    time.sleep(wait)
            prev_ts = ts

            if action.kind == "click" and event_index in keyframes_by_event:
                kf = keyframes_by_event[event_index]
                live = self.eyes.capture()
                new_xy = self.vision_resolver(  # type: ignore[misc]
                    kf["image_b64"],
                    live.to_base64_jpeg(quality=70, max_width=1024),
                    (action.args["x"], action.args["y"]),
                )
                if new_xy is not None:
                    action = Action("click", {**action.args, "x": new_xy[0], "y": new_xy[1]})

            prev_start = time.monotonic()
            self.hands._dispatch(action)


class SkillStore:
    """File-system store for learned skills (one JSON per skill)."""

    def __init__(self, root: str | Path = DEFAULT_STORE_DIR):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
        return self.root / f"{safe}.json"

    def save(self, skill: Skill) -> Path:
        path = self._path(skill.name)
        path.write_text(json.dumps(skill.to_dict(), indent=2))
        return path

    def load(self, name: str) -> Skill:
        path = self._path(name)
        if not path.exists():
            raise FileNotFoundError(f"No skill named {name!r} in {self.root}")
        return Skill.from_dict(json.loads(path.read_text()))

    def list(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for p in sorted(self.root.glob("*.json")):
            try:
                d = json.loads(p.read_text())
                out.append(
                    {
                        "name": d.get("name"),
                        "description": d.get("description", ""),
                        "events": len(d.get("events", [])),
                        "keyframes": len(d.get("keyframes", [])),
                        "created_at": d.get("created_at"),
                        "path": str(p),
                    }
                )
            except Exception:
                continue
        return out

    def delete(self, name: str) -> bool:
        path = self._path(name)
        if path.exists():
            path.unlink()
            return True
        return False


def decode_keyframe_image(kf: dict) -> Image.Image:
    """Helper: decode a keyframe's base64 JPEG back to a PIL Image."""
    return Image.open(io.BytesIO(base64.b64decode(kf["image_b64"])))
