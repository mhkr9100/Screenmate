"""Smoke tests that run without a display, a mouse or a keyboard.

Everything that needs a real desktop (screen capture, input hooks, actual
clicks) is replaced by a fake or run through `Hands(dry_run=True)`.
"""

from __future__ import annotations

import asyncio

import pytest
from PIL import Image

import screenmate
from screenmate import Hands, Replayer, Skill, SkillStore, cli
from screenmate.eyes import Frame


def ev(kind: str, t: float, **data) -> dict:
    return {"kind": kind, "timestamp": t, "data": data}


def press(key: str, t: float = 0.0) -> dict:
    return ev("key_press", t, key=key)


def release(key: str, t: float = 0.0) -> dict:
    return ev("key_release", t, key=key)


def compiled(*events: dict) -> list[tuple[str, dict]]:
    return [(a.kind, a.args) for a in Skill(name="t", events=list(events)).to_actions()]


class FakeEyes:
    def capture(self, monitor=None) -> Frame:
        img = Image.new("RGB", (64, 48), "white")
        return Frame(image=img, timestamp=0.0, monitor=1, width=64, height=48, phash=None)


def test_public_api_imports():
    assert screenmate.__version__
    for name in screenmate.__all__:
        assert hasattr(screenmate, name)


def test_cli_help_lists_commands(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for command in ("record", "list", "replay", "delete", "shot"):
        assert command in out


def test_frame_encodes_and_downscales():
    img = Image.new("RGB", (2560, 1440), "navy")
    frame = Frame(image=img, timestamp=0.0, monitor=1, width=2560, height=1440, phash=None)
    jpeg = Image.open(__import__("io").BytesIO(frame.to_jpeg_bytes(max_width=1280)))
    assert jpeg.format == "JPEG"
    assert jpeg.size == (1280, 720)
    assert frame.to_base64_jpeg().isascii()


def test_skill_store_round_trip(tmp_path):
    store = SkillStore(tmp_path)
    skill = Skill(name="my skill/1", description="demo", events=[press("a")])
    path = store.save(skill)
    assert path.parent == tmp_path  # name is sanitised, cannot escape the store
    loaded = store.load("my skill/1")
    assert loaded.to_dict() == skill.to_dict()
    assert [s["name"] for s in store.list()] == ["my skill/1"]
    assert store.delete("my skill/1") is True
    assert store.delete("my skill/1") is False
    with pytest.raises(FileNotFoundError):
        store.load("my skill/1")


def test_typed_text_collapses_and_keeps_shifted_characters():
    actions = compiled(
        press("shift"), press("H"), release("H"), release("shift"),
        press("i"), release("i"), press("enter"), release("enter"),
    )
    assert actions == [
        ("type_text", {"text": "Hi", "interval": 0.02}),
        ("press", {"key": "enter"}),
    ]


def test_modifier_combo_becomes_hotkey():
    assert compiled(press("ctrl_l"), press("s"), release("s"), release("ctrl_l")) == [
        ("hotkey", {"keys": ["ctrl", "s"]})
    ]
    # Some platforms report the control character instead of the letter.
    assert compiled(press("ctrl"), press("\x13"), release("ctrl")) == [
        ("hotkey", {"keys": ["ctrl", "s"]})
    ]
    assert compiled(
        press("ctrl_l"), press("shift"), press("T"), release("shift"), release("ctrl_l")
    ) == [("hotkey", {"keys": ["ctrl", "shift", "t"]})]
    assert compiled(press("shift"), press("tab"), release("shift")) == [
        ("hotkey", {"keys": ["shift", "tab"]})
    ]


def test_key_names_are_translated_for_pyautogui():
    assert compiled(press("page_up"), press("caps_lock")) == [
        ("press", {"key": "pageup"}),
        ("press", {"key": "capslock"}),
    ]


def test_lone_modifier_tap_is_replayed_but_bare_shift_is_not():
    assert compiled(press("alt_l"), release("alt_l")) == [("press", {"key": "alt"})]
    assert compiled(press("shift"), release("shift")) == []


def test_clicks_and_scrolls_compile():
    assert compiled(
        ev("mouse_click", 1.0, x=10, y=20, button="right"),
        ev("mouse_scroll", 2.0, x=10, y=20, dx=0, dy=-3),
        ev("mouse_move", 3.0, x=1, y=1),
    ) == [
        ("click", {"x": 10, "y": 20, "button": "right", "clicks": 1}),
        ("scroll", {"dy": -3, "x": 10, "y": 20}),
    ]


def test_dry_run_replay_logs_actions_without_touching_the_desktop():
    skill = Skill(
        name="t",
        events=[ev("mouse_click", 1.0, x=5, y=6, button="left"), press("a", 60.0)],
    )
    hands = Hands(dry_run=True)
    Replayer(hands=hands, eyes=FakeEyes()).replay(skill)
    assert [a.kind for a in hands.log] == ["click", "type_text"]


def test_replay_keeps_recorded_pauses_scaled_and_capped(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("screenmate.skills.time.sleep", sleeps.append)
    skill = Skill(
        name="t",
        events=[
            ev("mouse_click", 10.0, x=1, y=1),
            ev("mouse_click", 12.0, x=2, y=2),
            ev("mouse_click", 112.0, x=3, y=3),
        ],
    )
    # on_action returning False vetoes the real click, so no display is needed.
    hands = Hands(on_action=lambda action: False)
    Replayer(hands=hands, eyes=FakeEyes(), max_gap=5.0).replay(skill, speed=2.0)
    assert len(sleeps) == 2
    assert sleeps[0] == pytest.approx(1.0, abs=0.1)  # 2 s gap at 2x
    assert sleeps[1] == pytest.approx(2.5, abs=0.1)  # 100 s gap capped to 5 s, at 2x


def test_vision_resolver_gets_the_keyframe_of_the_right_click():
    # Event 0 is typing, so the click is event 2 but action 1. Keyframes are
    # indexed by event, and must still find their click.
    skill = Skill(
        name="t",
        events=[press("a"), release("a"), ev("mouse_click", 1.0, x=100, y=100)],
        keyframes=[{"event_index": 2, "timestamp": 1.0, "image_b64": "KF", "width": 64, "height": 48}],
    )
    seen = []

    def resolver(keyframe_b64, live_b64, original_xy):
        seen.append((keyframe_b64, original_xy))
        return (7, 8)

    hands = Hands(dry_run=True)
    Replayer(hands=hands, eyes=FakeEyes(), vision_resolver=resolver, adapt_clicks=True).replay(skill)
    assert seen == [("KF", (100, 100))]
    assert hands.log[-1].args["x"] == 7 and hands.log[-1].args["y"] == 8


def test_recording_stop_chord_is_stripped():
    events = [
        ev("mouse_click", 1.0, x=1, y=1),
        press("c"), release("c"),
        press("ctrl_l"), press("\x03"),
    ]
    assert cli._strip_trailing_interrupt(events) == events[:1]
    assert cli._strip_trailing_interrupt([]) == []


def test_cli_dry_run_replay_prints_actions(tmp_path, monkeypatch, capsys):
    SkillStore(tmp_path).save(Skill(name="demo", events=[press("h"), press("i")]))
    monkeypatch.setattr(cli, "SkillStore", lambda: SkillStore(tmp_path))
    assert cli.main(["list"]) == 0
    assert cli.main(["replay", "demo", "--dry-run", "--delay", "0"]) == 0
    out = capsys.readouterr().out
    assert "demo" in out and "type_text" in out and "'hi'" in out


def test_mcp_server_registers_tools():
    pytest.importorskip("mcp.server.fastmcp")
    from screenmate.adapters.mcp_server import _build_server

    tools = {t.name for t in asyncio.run(_build_server().list_tools())}
    assert {"see_screen", "click", "type_text", "run_skill", "start_recording_skill"} <= tools


def test_langchain_tools_build(tmp_path):
    pytest.importorskip("langchain_core")
    from screenmate.adapters.langchain import build_tools

    tools = build_tools(store=SkillStore(tmp_path), dry_run=True)
    names = {t.name for t in tools}
    assert {"see_screen", "click", "type_text", "run_skill"} <= names
    by_name = {t.name: t for t in tools}
    assert by_name["type_text"].invoke({"text": "hello"}) == "typed 5 chars"
    assert by_name["list_skills"].invoke({}) == []
