# Screenmate - Macros inspired skill

> **Eyes, hands, and ears for AI agents.**
> Record a human workflow once. Let any agent (OpenClaw, Claude Desktop, Cursor, LangChain) replay it on command.

`screenmate` is a small, local-first Python package that gives any AI agent the four senses it needs to operate a real computer:

| Module | Sense | Backed by |
|---|---|---|
| `Eyes` | screen capture + change detection | `mss` + `imagehash` |
| `Hands` | mouse + keyboard actuation | `pyautogui` |
| `Ears` | global OS input hooks | `pynput` |
| `Skills` | record / save / replay workflows | local JSON |

**Why it exists.** Every "AI watches your screen" demo today re-implements the same five primitives. screenmate is just those five primitives, factored once, with adapters so you can plug them into any agent host you already use.

---

## The core insight

> Vision is the *fallback* sense, not the primary one.
>
> Excel macros work because Excel **listens to its own input events** — not because something watches the pixels. The desktop equivalent is OS-level input hooks. screenmate uses vision **only** when the screen has actually changed, or when an existing recorded skill needs to re-locate a button that moved.

This keeps token cost near zero during recording, and bounds it tightly during replay.

---

## Install

```bash
pip install screenmate              # core
pip install screenmate[mcp]         # + Claude Desktop / Cursor adapter
pip install screenmate[langchain]   # + LangChain tools
```

On **macOS**, grant **Accessibility** + **Screen Recording** + **Input Monitoring** to the Python process you run. Without these, `pynput` and `mss` silently see nothing.

---

## Quickstart — record a skill, replay it

```bash
# Record yourself doing the workflow once (Ctrl+C to stop)
screenmate record mark_attendance --description "open both sheets and mark today"

# Later — replay it
screenmate replay mark_attendance
```

Or from Python:

```python
from screenmate import Recorder, Replayer, SkillStore

rec = Recorder()
rec.start()
input("Do the workflow, then press ENTER to stop...")
skill = rec.stop("mark_attendance", "open both sheets and mark today")
SkillStore().save(skill)

# ...later
Replayer().replay(SkillStore().load("mark_attendance"))
```

---

## Plug into your agent

### OpenClaw / Open Interpreter

```python
from interpreter import interpreter
from screenmate.adapters.open_interpreter import attach

attach(interpreter)
interpreter.chat("Open Sheets and run my mark_attendance skill.")
```

`attach()` injects `eyes`, `hands`, `store` into the interpreter's Python namespace and appends a short capabilities section to the system prompt.

### Claude Desktop / Cursor (MCP)

Add to your MCP config:

```json
{
  "mcpServers": {
    "screenmate": { "command": "screenmate-mcp" }
  }
}
```

Every screenmate primitive — `see_screen`, `click`, `type_text`, `start_recording_skill`, `run_skill`, … — instantly becomes a tool the agent can call. No extra glue.

### LangChain / LangGraph

```python
from langgraph.prebuilt import create_react_agent
from langchain_anthropic import ChatAnthropic
from screenmate.adapters.langchain import build_tools

agent = create_react_agent(ChatAnthropic(model="claude-sonnet-4-5"), tools=build_tools())
agent.invoke({"messages": [("user", "Take a screenshot and tell me what app is focused.")]})
```

---

## API surface

```python
from screenmate import Eyes, Hands, Ears, Recorder, Replayer, SkillStore

eyes = Eyes()
frame = eyes.capture()             # → Frame (PIL image + phash)
b64   = frame.to_base64_jpeg()     # ready for any vision LLM

hands = Hands(dry_run=False)
hands.click(x=512, y=384)
hands.type_text("hello world")
hands.hotkey("cmd", "s")

ears = Ears()
ears.start()
events = ears.stop()               # list[InputEvent]

store = SkillStore()
store.list()                       # → [{name, description, events, ...}]
```

### Skills are portable JSON

```json
{
  "name": "mark_attendance",
  "description": "open both sheets and mark today",
  "events": [
    {"kind": "mouse_click", "timestamp": 1.0, "data": {"x": 213, "y": 98, "button": "left"}},
    {"kind": "key_press",   "timestamp": 1.2, "data": {"key": "y"}}
  ],
  "keyframes": [
    {"event_index": 0, "timestamp": 1.0, "image_b64": "...", "width": 1024, "height": 640}
  ]
}
```

Drop in a `vision_resolver` callable on `Replayer` to let any vision LLM re-locate moved buttons by comparing each keyframe to the live screen.

---

## What screenmate is *not*

- Not a 24/7 screen-watcher. Models don't actually see video — they see frames. screenmate captures frames only when an agent needs one.
- Not a hosted product. Everything runs locally; your screen never leaves your machine.
- Not an agent itself. It is a clean set of primitives + adapters; the brain is whatever LLM you point at it.

---

## License

MIT.
