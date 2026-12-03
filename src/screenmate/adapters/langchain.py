"""LangChain adapter — exposes screenmate as a set of LangChain tools.

Usage
-----

>>> from langchain_anthropic import ChatAnthropic
>>> from langgraph.prebuilt import create_react_agent
>>> from screenmate.adapters.langchain import build_tools
>>>
>>> llm = ChatAnthropic(model="claude-sonnet-4-5")
>>> agent = create_react_agent(llm, tools=build_tools())
>>> agent.invoke({"messages": [("user", "Open VS Code and create a new file.")]})

Each tool is a small, well-typed wrapper around Hands / Eyes / SkillStore
so the LLM can decide which one to call.
"""

from __future__ import annotations

from typing import Any

from screenmate.eyes import Eyes
from screenmate.hands import Hands
from screenmate.skills import Recorder, Replayer, SkillStore


def build_tools(
    *,
    eyes: Eyes | None = None,
    hands: Hands | None = None,
    store: SkillStore | None = None,
    dry_run: bool = False,
) -> list[Any]:
    """Return a list of LangChain `BaseTool` instances. Imports langchain lazily."""

    try:
        from langchain_core.tools import tool
    except ImportError as exc:
        raise ImportError(
            "LangChain adapter requires `langchain-core`. "
            "Install with: pip install screenmate[langchain]"
        ) from exc

    eyes = eyes or Eyes()
    hands = hands or Hands(dry_run=dry_run)
    store = store or SkillStore()
    state: dict[str, Recorder] = {}

    @tool
    def see_screen() -> str:
        """Capture the current screen and return it as a base64-encoded JPEG.
        Use this when you need to know what the user is looking at.
        The image is downscaled to at most 1280 px wide; click coordinates are
        in real screen pixels, so call `screen_size` and scale accordingly."""
        frame = eyes.capture()
        return frame.to_base64_jpeg()

    @tool
    def screen_size() -> dict:
        """Return the screen size in pixels as {'width': w, 'height': h}."""
        w, h = hands.size()
        return {"width": w, "height": h}

    @tool
    def click(x: int, y: int, button: str = "left") -> str:
        """Click the mouse at absolute screen coordinates (x, y).
        button is 'left', 'right', or 'middle'."""
        hands.click(x, y, button=button)  # type: ignore[arg-type]
        return f"clicked {button} at ({x},{y})"

    @tool
    def type_text(text: str) -> str:
        """Type the given text via the keyboard at the current focus."""
        hands.type_text(text)
        return f"typed {len(text)} chars"

    @tool
    def press_key(key: str) -> str:
        """Press a single key by name (e.g. 'enter', 'tab', 'esc', 'cmd')."""
        hands.press(key)
        return f"pressed {key}"

    @tool
    def hotkey(keys: list[str]) -> str:
        """Press a key combo, e.g. ['ctrl','c'] or ['cmd','shift','t']."""
        hands.hotkey(*keys)
        return f"hotkey {'+'.join(keys)}"

    @tool
    def scroll(dy: int) -> str:
        """Scroll vertically by dy clicks (positive = up, negative = down)."""
        hands.scroll(dy)
        return f"scrolled {dy}"

    @tool
    def list_skills() -> list[dict]:
        """List all saved screenmate skills."""
        return store.list()

    @tool
    def run_skill(name: str) -> str:
        """Replay a previously recorded skill by name."""
        skill = store.load(name)
        Replayer(hands=hands, eyes=eyes).replay(skill)
        return f"replayed skill {name!r} ({len(skill.events)} events)"

    @tool
    def start_recording_skill() -> str:
        """Start recording the user's mouse + keyboard input as a new skill.
        Call `stop_recording_skill` to save it."""
        rec = Recorder(eyes=eyes)
        rec.start()
        state["recorder"] = rec
        return "recording started"

    @tool
    def stop_recording_skill(name: str, description: str = "") -> str:
        """Stop the active recording and save it as a named skill."""
        rec = state.pop("recorder", None)
        if rec is None:
            return "no active recording"
        skill = rec.stop(name, description)
        store.save(skill)
        return f"saved skill {name!r} with {len(skill.events)} events"

    return [
        see_screen,
        screen_size,
        click,
        type_text,
        press_key,
        hotkey,
        scroll,
        list_skills,
        run_skill,
        start_recording_skill,
        stop_recording_skill,
    ]
