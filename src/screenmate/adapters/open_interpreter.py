"""Open Interpreter adapter for screenmate.

Usage
-----

>>> from interpreter import interpreter
>>> from screenmate.adapters.open_interpreter import attach
>>> attach(interpreter)
>>> interpreter.chat("Open the README file in VS Code.")

`attach()` does three things:

    1. Appends a short capabilities section to `interpreter.system_message`
       so the LLM knows the helpers exist.
    2. Injects `screenmate` (and its core objects) into the interpreter's
       Python execution namespace so generated code can call them directly.
    3. Returns the bound (eyes, hands, store) tuple in case the caller wants
       to plug a custom approval/dry-run gate.
"""

from __future__ import annotations

from typing import Any

from screenmate.eyes import Eyes
from screenmate.hands import Hands
from screenmate.skills import Recorder, Replayer, SkillStore

SYSTEM_PROMPT_FRAGMENT = """
## Screen Control (screenmate)

You can see and operate the user's desktop via the `screenmate` package, which
is already imported into your Python environment as the objects:

  * `eyes`    — screen capture (`eyes.capture()` returns a Frame; `.to_base64_jpeg()`).
  * `hands`   — mouse + keyboard (`hands.click(x, y)`, `hands.type_text("...")`,
                `hands.hotkey("ctrl", "c")`, `hands.scroll(-3)`, `hands.press("enter")`).
  * `store`   — saved skills (`store.list()`, `store.load(name)`, `store.save(skill)`).
  * `Recorder`, `Replayer` — record a workflow once, replay it later.

Rules:

  * Always describe what you are about to do BEFORE clicking or typing.
  * For destructive or irreversible actions (sending email, deleting, paying),
    ask the user to confirm first.
  * Prefer replaying an existing saved skill (`store.list()`) over generating
    raw clicks from scratch.
"""


def attach(interpreter: Any, *, dry_run: bool = False) -> tuple[Eyes, Hands, SkillStore]:
    """Bind screenmate into a running Open Interpreter instance.

    Parameters
    ----------
    interpreter : `interpreter.interpreter`
        The Open Interpreter singleton (or any compatible object exposing
        `system_message: str` and `computer.run` / a Python execution surface).
    dry_run : bool
        If True, `hands` actions are logged but not executed.
    """
    eyes = Eyes()
    hands = Hands(dry_run=dry_run)
    store = SkillStore()

    if hasattr(interpreter, "system_message"):
        if SYSTEM_PROMPT_FRAGMENT.strip() not in (interpreter.system_message or ""):
            interpreter.system_message = (
                (interpreter.system_message or "") + "\n" + SYSTEM_PROMPT_FRAGMENT
            )

    _inject_into_interpreter(interpreter, eyes=eyes, hands=hands, store=store)
    return eyes, hands, store


def _inject_into_interpreter(interpreter: Any, **objects: Any) -> None:
    """Push helper objects into the interpreter's Python execution namespace.

    Open Interpreter exposes a `computer` with language runtimes; the cleanest
    cross-version way to seed names is to run a small bootstrap snippet that
    re-imports screenmate inside the runtime. We try a few known surfaces and
    fall back to no-op (the prompt fragment alone is still useful).
    """
    bootstrap = (
        "import screenmate as _sm\n"
        "from screenmate import Eyes as _Eyes, Hands as _Hands, SkillStore as _Store\n"
        "from screenmate.skills import Recorder, Replayer\n"
        "eyes = _Eyes()\n"
        "hands = _Hands()\n"
        "store = _Store()\n"
    )

    computer = getattr(interpreter, "computer", None)
    if computer is not None:
        for runtime_attr in ("python", "shell"):
            runtime = getattr(computer, runtime_attr, None)
            if runtime is None:
                continue
            run = getattr(runtime, "run", None)
            if callable(run) and runtime_attr == "python":
                try:
                    run(bootstrap)
                    return
                except Exception:
                    pass

    namespace = getattr(interpreter, "namespace", None)
    if isinstance(namespace, dict):
        namespace.update(objects)
        namespace["Recorder"] = Recorder
        namespace["Replayer"] = Replayer
