"""Adapters — make screenmate usable from any agent framework.

Each adapter exposes the same five high-level capabilities:

    see()                           # capture screen → base64 JPEG
    click(x, y, button="left")      # click coordinates
    type_text(text)                 # type a string
    record_skill(name)              # start recording a workflow
    stop_recording(name, desc="")   # save it as a Skill
    run_skill(name)                 # replay it

Pick the adapter that matches your agent host. They are all thin wrappers
over the core (Eyes, Hands, Recorder, Replayer, SkillStore).
"""
