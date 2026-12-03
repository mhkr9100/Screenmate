"""screenmate CLI — record, list, replay skills from the terminal.

Examples
--------

  $ screenmate record mark_attendance --description "open both sheets and copy column B"
  Recording... press Ctrl+C to stop.

  $ screenmate list

  $ screenmate replay mark_attendance

  $ screenmate shot --out screen.jpg
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from screenmate.eyes import Eyes
from screenmate.hands import Hands
from screenmate.skills import Recorder, Replayer, SkillStore


def _cmd_record(args: argparse.Namespace) -> int:
    rec = Recorder()
    store = SkillStore()
    print(f"[screenmate] recording skill {args.name!r}. Press Ctrl+C to stop.")
    rec.start()
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        skill = rec.stop(args.name, args.description or "")
        skill.events = _strip_trailing_interrupt(skill.events)
        path = store.save(skill)
        print(
            f"\n[screenmate] saved {len(skill.events)} events, "
            f"{len(skill.keyframes)} keyframes -> {path}"
        )
    return 0


def _strip_trailing_interrupt(events: list[dict]) -> list[dict]:
    """Drop the Ctrl+C that stopped the recording from the end of the trace,
    so replaying the skill does not send Ctrl+C to whatever has focus."""
    stop_keys = {"ctrl", "ctrl_l", "ctrl_r", "c", "C", "\x03"}
    end = len(events)
    while end > 0:
        ev = events[end - 1]
        if ev.get("kind") in ("key_press", "key_release") and ev.get("data", {}).get("key") in stop_keys:
            end -= 1
        else:
            break
    return events[:end]


def _cmd_list(_: argparse.Namespace) -> int:
    store = SkillStore()
    skills = store.list()
    if not skills:
        print("[screenmate] no skills saved yet")
        return 0
    print(f"{'NAME':<28}  {'EVENTS':>7}  {'KEYFRAMES':>9}  DESCRIPTION")
    for s in skills:
        print(
            f"{s['name']:<28}  {s['events']:>7}  {s['keyframes']:>9}  "
            f"{s.get('description','')}"
        )
    return 0


def _cmd_replay(args: argparse.Namespace) -> int:
    store = SkillStore()
    skill = store.load(args.name)
    print(
        f"[screenmate] replaying {skill.name!r} in {args.delay}s "
        f"({len(skill.events)} events). Move mouse to top-left to abort."
    )
    time.sleep(args.delay)
    hands = Hands(dry_run=args.dry_run)
    Replayer(hands=hands).replay(skill, speed=args.speed)
    if args.dry_run:
        for action in hands.log:
            print(f"  {action.kind:<10} {action.args}")
    print("[screenmate] done")
    return 0


def _cmd_delete(args: argparse.Namespace) -> int:
    store = SkillStore()
    ok = store.delete(args.name)
    print(f"[screenmate] {'deleted' if ok else 'not found'}: {args.name}")
    return 0 if ok else 1


def _cmd_shot(args: argparse.Namespace) -> int:
    eyes = Eyes()
    frame = eyes.capture()
    out = Path(args.out)
    frame.save(out)
    print(f"[screenmate] saved {out} ({frame.width}x{frame.height})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="screenmate", description="Eyes, hands, and ears for AI agents.")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record", help="record a new skill from your live input")
    r.add_argument("name")
    r.add_argument("-d", "--description", default="")
    r.set_defaults(func=_cmd_record)

    l = sub.add_parser("list", help="list saved skills")
    l.set_defaults(func=_cmd_list)

    rp = sub.add_parser("replay", help="replay a saved skill")
    rp.add_argument("name")
    rp.add_argument("--speed", type=float, default=1.0)
    rp.add_argument("--delay", type=float, default=3.0, help="seconds before replay starts")
    rp.add_argument("--dry-run", action="store_true", help="print the actions instead of performing them")
    rp.set_defaults(func=_cmd_replay)

    d = sub.add_parser("delete", help="delete a saved skill")
    d.add_argument("name")
    d.set_defaults(func=_cmd_delete)

    s = sub.add_parser("shot", help="take a single screenshot")
    s.add_argument("--out", default="screenmate-shot.png")
    s.set_defaults(func=_cmd_shot)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
