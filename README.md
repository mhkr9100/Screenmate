# Screenmate

**Eyes, hands, and ears for AI agents.** Screenmate is a small, local Python package that captures the screen, drives the mouse and keyboard, and listens to your input, so you can record a desktop workflow once and let an agent (or a plain script) replay it.

It is a set of building blocks plus thin adapters, not an agent: the "brain" is whatever model or framework you connect.

| Module | What it does | Built on |
|---|---|---|
| `Eyes` | screenshots, with cheap change detection | `mss`, `ImageHash` |
| `Hands` | mouse and keyboard control | `pyautogui` |
| `Ears` | global mouse and keyboard hooks | `pynput` |
| `Recorder` / `Replayer` / `SkillStore` | record, save and replay workflows ("skills") | plain JSON files |

The design idea: input hooks are the primary sense and vision is the fallback. A recording is the exact clicks and keys you made, so replaying it costs no model calls. Screenshots are taken only at each click, and only looked at if you plug in a model to re-locate a button that moved.

> **Read [Safety and privacy](#safety-and-privacy) before recording anything.** A recording contains every key you press, including passwords.

## Install

Screenmate is not on PyPI. Install it from GitHub (Python 3.10+):

```bash
pip install "git+https://github.com/mhkr9100/Screenmate.git"

# with the MCP server or the LangChain tools
pip install "screenmate[mcp] @ git+https://github.com/mhkr9100/Screenmate.git"
pip install "screenmate[langchain] @ git+https://github.com/mhkr9100/Screenmate.git"
```

Or clone it, which is the better route if you plan to change it:

```bash
git clone https://github.com/mhkr9100/Screenmate.git
cd Screenmate
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[mcp,langchain,dev]"
pytest
```

### What each OS needs

| OS | Needed |
|---|---|
| **macOS** | In System Settings → Privacy & Security, grant **Accessibility**, **Input Monitoring** and **Screen Recording** to the app that runs Python (Terminal, iTerm, your IDE, or Claude Desktop for the MCP server). Without them nothing errors: recordings are simply empty and screenshots show only the wallpaper. |
| **Windows** | No special permission. To control or record a window that runs as administrator, run Screenmate as administrator too. |
| **Linux** | An **X11** session; Wayland is not supported by the underlying libraries. `pyautogui` also needs tkinter: `sudo apt-get install python3-tk python3-dev`. |

## Quick start

```bash
# Check that capture works
screenmate shot --out screen.png

# Record: do the workflow, then come back to this terminal and press Ctrl+C
screenmate record my_first_skill --description "what this does"

# See what was saved, and what a replay would do, without touching anything
screenmate list
screenmate replay my_first_skill --dry-run

# Replay for real. You get 3 seconds to focus the right window.
# Slam the mouse into the top-left corner of the screen to abort.
screenmate replay my_first_skill
screenmate replay my_first_skill --speed 2

screenmate delete my_first_skill
```

The same thing from Python:

```python
import time
from screenmate import Recorder, Replayer, SkillStore

rec = Recorder()
rec.start()
time.sleep(15)                      # do the workflow now
skill = rec.stop("my_first_skill", "what this does")
SkillStore().save(skill)

Replayer().replay(SkillStore().load("my_first_skill"))
```

## How the pieces fit

```
record:   Ears (every click and key)  ──┐
          Eyes (one screenshot per click)┴─▶ Recorder ─▶ Skill ─▶ SkillStore (JSON on disk)

replay:   SkillStore ─▶ Skill ─▶ Replayer ─▶ Hands (clicks, typing, hotkeys)
                                     └─ optional vision_resolver(keyframe, live screen) ─▶ new click position
```

```python
from screenmate import Eyes, Hands, Ears

eyes = Eyes()
frame = eyes.capture()               # Frame: PIL image, size, perceptual hash
b64 = frame.to_base64_jpeg()         # downscaled JPEG for a vision model
eyes.changed_since(frame)            # True if the screen now looks different

hands = Hands(dry_run=False)
hands.click(512, 384)
hands.type_text("hello world")
hands.hotkey("ctrl", "s")

ears = Ears()
ears.start()
events = ears.stop()                 # list[InputEvent]
```

A skill is a JSON file you can read, edit, copy to another machine or write by hand:

```json
{
  "name": "my_first_skill",
  "description": "what this does",
  "events": [
    {"kind": "mouse_click", "timestamp": 1.0, "data": {"x": 213, "y": 98, "button": "left"}},
    {"kind": "key_press",   "timestamp": 1.4, "data": {"key": "y"}},
    {"kind": "key_press",   "timestamp": 2.0, "data": {"key": "ctrl_l"}},
    {"kind": "key_press",   "timestamp": 2.1, "data": {"key": "s"}},
    {"kind": "key_release", "timestamp": 2.2, "data": {"key": "ctrl_l"}}
  ],
  "keyframes": [
    {"event_index": 0, "timestamp": 1.0, "image_b64": "...", "width": 1920, "height": 1080}
  ]
}
```

Event kinds are `mouse_click`, `mouse_scroll`, `key_press`, `key_release` and `mouse_move` (moves are not recorded by default and never replayed). On replay, runs of characters become typed text, a key pressed while Ctrl/Alt/Cmd is held becomes a hotkey, and the pauses between actions are kept (divided by `speed`, capped at 5 seconds; change with `Replayer(max_gap=...)`).

## Connect it to an agent

### MCP hosts (Claude Desktop, Cursor, and others)

Install with the `mcp` extra, then add the server to your host's MCP config:

```json
{
  "mcpServers": {
    "screenmate": { "command": "screenmate-mcp" }
  }
}
```

If the host cannot find the command, use the full path (`which screenmate-mcp`, or `where screenmate-mcp` on Windows). The server speaks stdio and exposes 15 tools: `see_screen`, `screen_size`, `mouse_position`, `click`, `move`, `drag`, `type_text`, `press_key`, `hotkey`, `scroll`, `list_skills`, `run_skill`, `delete_skill`, `start_recording_skill`, `stop_recording_skill`.

`see_screen` sends a screenshot to the model your host uses. The server itself has no approval step: your host's tool-approval prompt is the only thing between the model and your mouse.

### LangChain / LangGraph

```python
from screenmate.adapters.langchain import build_tools

tools = build_tools()            # build_tools(dry_run=True) to log instead of act
# pass `tools` to any tool-calling agent, e.g. langgraph.prebuilt.create_react_agent(llm, tools=tools)
```

`see_screen` here returns the screenshot as a base64 JPEG string. Turning that into an image message for your model is up to your agent code.

### Open Interpreter

```python
from interpreter import interpreter
from screenmate.adapters.open_interpreter import attach

attach(interpreter)              # attach(interpreter, dry_run=True) to log instead of act
interpreter.chat("List my saved skills and run my_first_skill.")
```

`attach()` adds a short section to the system message and defines `eyes`, `hands`, `store`, `Recorder` and `Replayer` in the interpreter's Python session.

## Make it your own

**Write or edit a skill.** Skills live in `~/.screenmate/skills/<name>.json`. Record one and trim it in a text editor, or write the events by hand in the format above. `SkillStore("some/other/dir")` keeps skills somewhere else, for example inside a project.

**Let a model fix moved buttons.** `Replayer` accepts a function that gets the screenshot taken at recording time, the live screen and the original coordinates, and returns where to click instead (or `None` to keep the original). Screenmate ships no model; you supply it:

```python
def resolver(keyframe_b64: str, live_b64: str, original_xy: tuple[int, int]):
    ...  # ask your vision model; both images are JPEGs at most 1024 px wide
    return (new_x, new_y)            # in real screen pixels, or None

Replayer(vision_resolver=resolver, adapt_clicks=True).replay(skill)
```

**Put a gate in front of every action.** `Hands(on_action=fn)` calls `fn(action)` before each click or keystroke; return `False` to skip it. Use it for confirmation prompts, allow-lists or logging.

```python
def confirm(action):
    return input(f"{action.kind} {action.args} ok? [y/N] ").lower() == "y"

Replayer(hands=Hands(on_action=confirm)).replay(skill)
```

**Add an adapter.** An adapter is a thin wrapper: create `Eyes`, `Hands` and `SkillStore`, then expose their methods in whatever shape your framework wants. `src/screenmate/adapters/langchain.py` is about 130 lines and is the easiest one to copy.

## Safety and privacy

This tool controls your mouse and keyboard and records your input. Know what that means before you use it.

- **A recording is a keylogger trace.** Between `start` and `stop`, every key press and release, every click (position and button) and every scroll is recorded, in every application, not only the one you are demonstrating. If you type a password while recording, it is in the skill file in plain text.
- **Screenshots are taken at every click** during recording: the whole primary monitor, downscaled to 1024 px wide, stored as base64 JPEG inside the skill file. Whatever is on screen at that moment (mail, chats, other windows) is in the picture.
- **Where it goes.** Skills are plain, unencrypted JSON in `~/.screenmate/skills/`. Recording writes nothing else. The package makes no network connections of its own and has no telemetry.
- **What can leave your machine.** Whatever you connect it to. `see_screen` hands a screenshot to your agent, and the agent sends it to its model provider. Skill files contain screenshots and keystrokes, so look inside one before you share or commit it.
- **Replay is blind.** It clicks the recorded coordinates and types the recorded keys into whatever has focus. If the window is somewhere else, it clicks something else. Run `--dry-run` first, keep destructive steps out of skills, and remember the abort gesture: **move the mouse into the top-left corner of the screen**.
- **An agent with these tools can do anything you can do** at the keyboard. Use `Hands(on_action=...)` or your host's tool approval, and do not leave it unattended with access to things you care about.

## Limitations

- Clicks are replayed at absolute screen coordinates. A recording only works with the same screen resolution, scaling and window layout, unless you supply a `vision_resolver`.
- `screenmate record` stops on Ctrl+C in the terminal. The Ctrl+C itself is removed from the skill, but the click or Alt+Tab you used to get back to the terminal is recorded. Check with `--dry-run` and delete the trailing events from the JSON if needed.
- Typing goes through `pyautogui`, which only reliably types characters found on a US keyboard layout. Accented letters, non-Latin text and emoji may be dropped. On macOS, Option+key combinations may be recorded as the character they produce rather than as a hotkey.
- Mouse drags are not recorded (a drag replays as a click at its start point), and neither are mouse movements.
- Keyframes show the primary monitor only. Clicks on other monitors are recorded with correct coordinates but the wrong picture.
- On HiDPI/Retina displays screenshots are in physical pixels and clicks are in logical points. Agents should scale from the image to `screen_size`, as the tool descriptions say.
- `Hands.click_image()` (template matching) needs `opencv-python` installed; without it, it always returns `False`.
- Linux needs X11 and tkinter (see above). Wayland does not work.
- Tested here on Linux under a virtual X display (capture, input, record, replay, MCP server). The Windows display-scaling handling and the Open Interpreter adapter have not been verified by automated tests.

## Development

```bash
pip install -e ".[mcp,langchain,dev]"
pytest          # runs without a display: capture and input are faked or dry-run
ruff check src tests
```

## License

MIT, as declared in `pyproject.toml`.
