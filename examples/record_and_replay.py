"""End-to-end example: record a tiny workflow, save it, replay it.

Run:

    python examples/record_and_replay.py record  my_demo
    python examples/record_and_replay.py list
    python examples/record_and_replay.py replay my_demo
"""

from __future__ import annotations

import sys
import time

from screenmate import Recorder, Replayer, SkillStore
from screenmate.cli import strip_trailing_interrupt


def record(name: str) -> None:
    rec = Recorder()
    print(f"Recording {name!r}. Press Ctrl+C to stop.")
    rec.start()
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        skill = rec.stop(name)
        # Don't keep the Ctrl+C that stopped the recording as part of the skill.
        skill.events = strip_trailing_interrupt(skill.events)
        SkillStore().save(skill)
        print(f"\nSaved {len(skill.events)} events ({len(skill.keyframes)} keyframes).")


def replay(name: str) -> None:
    skill = SkillStore().load(name)
    print(f"Replaying {name!r} in 3s. Move mouse to top-left to abort.")
    time.sleep(3)
    Replayer().replay(skill)


def listing() -> None:
    for s in SkillStore().list():
        print(f"  {s['name']:<24}  {s['events']:>4} events  {s['description']}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: record_and_replay.py {record|replay|list} [name]")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "list":
        listing()
    elif cmd == "record":
        record(sys.argv[2])
    elif cmd == "replay":
        replay(sys.argv[2])
    else:
        print(f"unknown command: {cmd}")
        sys.exit(1)
