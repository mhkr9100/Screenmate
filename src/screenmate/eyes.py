"""Eyes — screen capture with cheap change detection.

Vision is the *fallback* sense in screenmate: we only ever look at pixels when
something has actually changed, and we only ship a frame to a model when an
agent explicitly asks for one. The rest of the time we sleep.
"""

from __future__ import annotations

import base64
import io
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import imagehash
import mss
from PIL import Image


@dataclass
class Frame:
    """A single captured screen frame plus metadata."""

    image: Image.Image
    timestamp: float
    monitor: int
    width: int
    height: int
    phash: imagehash.ImageHash

    def to_jpeg_bytes(self, quality: int = 80, max_width: int | None = 1280) -> bytes:
        img = self.image
        if max_width and img.width > max_width:
            ratio = max_width / img.width
            img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue()

    def to_base64_jpeg(self, quality: int = 80, max_width: int | None = 1280) -> str:
        return base64.b64encode(self.to_jpeg_bytes(quality, max_width)).decode("ascii")

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.image.save(p)
        return p


class Eyes:
    """On-demand screen capture with perceptual-hash change detection.

    Examples
    --------
    >>> eyes = Eyes()
    >>> frame = eyes.capture()
    >>> b64 = frame.to_base64_jpeg()  # ready for a vision LLM

    Streaming with change detection:

    >>> for frame in eyes.watch(fps=1, only_changes=True):
    ...     send_to_model(frame.to_base64_jpeg())
    """

    def __init__(self, monitor: int = 1, hash_size: int = 8):
        self.monitor = monitor
        self.hash_size = hash_size
        self._last_hash: imagehash.ImageHash | None = None

    def capture(self, monitor: int | None = None) -> Frame:
        """Grab a single screenshot of the requested monitor (1-indexed).

        Monitor 0 is the virtual "all monitors" capture in mss.
        """
        m_idx = self.monitor if monitor is None else monitor
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[m_idx])
            img = Image.frombytes("RGB", shot.size, shot.rgb)
        phash = imagehash.phash(img, hash_size=self.hash_size)
        return Frame(
            image=img,
            timestamp=time.time(),
            monitor=m_idx,
            width=img.width,
            height=img.height,
            phash=phash,
        )

    def changed_since(self, frame: Frame, threshold: int = 5) -> bool:
        """True if the live screen differs from `frame` by more than `threshold` bits."""
        live = self.capture(monitor=frame.monitor)
        return (live.phash - frame.phash) > threshold

    def watch(
        self,
        fps: float = 1.0,
        only_changes: bool = True,
        threshold: int = 5,
        max_frames: int | None = None,
    ) -> Iterator[Frame]:
        """Yield frames at `fps`. With `only_changes=True`, frames whose phash
        is within `threshold` bits of the previous one are dropped.

        This is a generator — caller decides when to stop. Designed for short
        bursts (e.g. during an active agent task), NOT for 24/7 streaming.
        """
        interval = 1.0 / max(fps, 0.01)
        n = 0
        while True:
            frame = self.capture()
            keep = True
            if only_changes and self._last_hash is not None:
                keep = (frame.phash - self._last_hash) > threshold
            self._last_hash = frame.phash
            if keep:
                yield frame
                n += 1
                if max_frames is not None and n >= max_frames:
                    return
            time.sleep(interval)

    def list_monitors(self) -> list[dict]:
        """Return the list of available monitors as dicts (left, top, width, height)."""
        with mss.mss() as sct:
            return list(sct.monitors)
