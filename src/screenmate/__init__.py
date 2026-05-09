"""Screenmate — eyes, hands, and ears for AI agents.

Record a human workflow once, let any agent replay it on command.
Pluggable into Open Interpreter, LangChain, Claude Desktop / Cursor (via MCP),
or any custom agent loop.
"""

from screenmate.eyes import Eyes
from screenmate.hands import Hands
from screenmate.ears import Ears, InputEvent
from screenmate.skills import Skill, SkillStore, Recorder, Replayer

__all__ = [
    "Eyes",
    "Hands",
    "Ears",
    "InputEvent",
    "Skill",
    "SkillStore",
    "Recorder",
    "Replayer",
]

__version__ = "0.1.0"
