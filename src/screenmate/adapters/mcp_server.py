"""MCP server — exposes screenmate over the Model Context Protocol.

Run it directly:

    screenmate-mcp                  # stdio transport (Claude Desktop / Cursor)

Then add to your MCP-aware host's config, e.g. for Claude Desktop:

    {
      "mcpServers": {
        "screenmate": {
          "command": "screenmate-mcp"
        }
      }
    }

This makes every screenmate capability — see screen, click, type, record a
skill, replay a skill — available as a tool to any MCP-speaking agent
(Claude Desktop, Cursor, custom hosts) without any extra glue code.
"""

from __future__ import annotations

import asyncio
import sys

from screenmate.eyes import Eyes
from screenmate.hands import Hands
from screenmate.skills import Recorder, Replayer, SkillStore


def _build_server():
    try:
        from mcp.server.fastmcp import FastMCP, Image
    except ImportError as exc:
        raise ImportError(
            "MCP adapter requires the `mcp` package (1.x). Install with: pip install 'screenmate[mcp]'"
        ) from exc

    server = FastMCP("screenmate")
    eyes = Eyes()
    hands = Hands()
    store = SkillStore()
    state: dict[str, Recorder] = {}

    @server.tool()
    def see_screen():  # no annotation: `Image` is imported lazily above
        """Capture the current screen and return it as a JPEG image.

        The image is downscaled to at most 1280 px wide. Click coordinates are
        in real screen pixels: call `screen_size` and scale accordingly."""
        return Image(data=eyes.capture().to_jpeg_bytes(), format="jpeg")

    @server.tool()
    def screen_size() -> dict:
        """Return screen size as {'width': w, 'height': h}."""
        w, h = hands.size()
        return {"width": w, "height": h}

    @server.tool()
    def mouse_position() -> dict:
        """Return current mouse position as {'x': x, 'y': y}."""
        x, y = hands.position()
        return {"x": x, "y": y}

    @server.tool()
    def click(x: int, y: int, button: str = "left", clicks: int = 1) -> str:
        """Click the mouse at absolute screen coordinates."""
        hands.click(x, y, button=button, clicks=clicks)  # type: ignore[arg-type]
        return f"clicked {button} x{clicks} at ({x},{y})"

    @server.tool()
    def move(x: int, y: int) -> str:
        """Move the mouse cursor to (x, y) without clicking."""
        hands.move(x, y)
        return f"moved to ({x},{y})"

    @server.tool()
    def drag(from_x: int, from_y: int, to_x: int, to_y: int) -> str:
        """Drag from (from_x, from_y) to (to_x, to_y) with the left button."""
        hands.drag((from_x, from_y), (to_x, to_y))
        return f"dragged ({from_x},{from_y}) -> ({to_x},{to_y})"

    @server.tool()
    def type_text(text: str) -> str:
        """Type a string at the current keyboard focus."""
        hands.type_text(text)
        return f"typed {len(text)} chars"

    @server.tool()
    def press_key(key: str) -> str:
        """Press a single key (e.g. 'enter', 'tab', 'esc')."""
        hands.press(key)
        return f"pressed {key}"

    @server.tool()
    def hotkey(keys: list[str]) -> str:
        """Press a key combination, e.g. ['ctrl','c'] or ['cmd','shift','t']."""
        hands.hotkey(*keys)
        return f"hotkey {'+'.join(keys)}"

    @server.tool()
    def scroll(dy: int) -> str:
        """Scroll vertically (positive = up, negative = down)."""
        hands.scroll(dy)
        return f"scrolled {dy}"

    @server.tool()
    def list_skills() -> list[dict]:
        """List every saved screenmate skill (name, description, size)."""
        return store.list()

    @server.tool()
    def run_skill(name: str) -> str:
        """Replay a saved skill by name."""
        skill = store.load(name)
        Replayer(hands=hands, eyes=eyes).replay(skill)
        return f"replayed {name!r} ({len(skill.events)} events)"

    @server.tool()
    def delete_skill(name: str) -> str:
        """Delete a saved skill."""
        ok = store.delete(name)
        return f"deleted {name!r}" if ok else f"no skill named {name!r}"

    @server.tool()
    def start_recording_skill() -> str:
        """Start recording the user's input as a new skill.
        Call `stop_recording_skill` to save it."""
        rec = Recorder(eyes=eyes)
        rec.start()
        state["recorder"] = rec
        return "recording started"

    @server.tool()
    def stop_recording_skill(name: str, description: str = "") -> str:
        """Stop the active recording and save it under `name`."""
        rec = state.pop("recorder", None)
        if rec is None:
            return "no active recording"
        skill = rec.stop(name, description)
        store.save(skill)
        return (
            f"saved skill {name!r} with {len(skill.events)} events "
            f"and {len(skill.keyframes)} keyframes"
        )

    return server


def main() -> None:
    """Entry point for the `screenmate-mcp` console script (stdio transport)."""
    server = _build_server()
    try:
        asyncio.run(server.run_stdio_async())
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
