"""
screenmate v0.0.2 — MCP server

Exposes Screenmate to Claude Desktop (or any MCP host) via two tools:
  - list_workflows()         : list all recorded workflows
  - replay_workflow(name)    : replay a recorded workflow

Run via Claude Desktop. To register, add this to claude_desktop_config.json:

{
  "mcpServers": {
    "screenmate": {
      "command": "C:/Users/fluid/OneDrive/Documents/MHKR/Screenmate-main/.venv/Scripts/python.exe",
      "args": ["C:/Users/fluid/OneDrive/Documents/MHKR/Screenmate-main/mcp_server.py"]
    }
  }
}
"""

import json
import subprocess
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP


REPO_ROOT = Path(__file__).parent
WORKFLOWS_DIR = REPO_ROOT / "workflows"
REPLAYER_SCRIPT = REPO_ROOT / "replayer.py"

mcp = FastMCP("screenmate")


@mcp.tool()
def list_workflows() -> list[dict]:
    """List all recorded screenmate workflows on this machine.

    Returns a list of workflows with name, duration in seconds, and event count.
    Use this to see what workflows are available before deciding which to replay.
    """
    if not WORKFLOWS_DIR.exists():
        return []

    out = []
    for d in sorted(WORKFLOWS_DIR.iterdir()):
        if not d.is_dir():
            continue
        wf_path = d / "workflow.json"
        if not wf_path.exists():
            continue
        try:
            with open(wf_path, encoding="utf-8") as f:
                data = json.load(f)
            out.append({
                "name": data.get("name", d.name),
                "duration_seconds": data.get("duration"),
                "event_count": len(data.get("events", [])),
            })
        except Exception as e:
            out.append({"name": d.name, "error": str(e)})
    return out


@mcp.tool()
def replay_workflow(name: str, speed: float = 1.0) -> str:
    """Replay a previously recorded screenmate workflow.

    IMPORTANT: replay starts after a 3-second countdown. The user MUST
    switch focus to the target application window during that countdown.
    Mouse and keyboard will be controlled automatically during replay.

    Args:
        name:  Workflow name (use list_workflows to see available ones).
        speed: Playback speed multiplier. 1.0 = real time, 2.0 = twice as fast.

    Returns: full log output from the replay run.
    """
    wf_path = WORKFLOWS_DIR / name / "workflow.json"
    if not wf_path.exists():
        available = [d.name for d in WORKFLOWS_DIR.iterdir() if d.is_dir()] if WORKFLOWS_DIR.exists() else []
        return f"ERROR: workflow '{name}' not found.\nAvailable workflows: {available}"

    try:
        result = subprocess.run(
            [sys.executable, str(REPLAYER_SCRIPT), name, str(speed)],
            capture_output=True,
            text=True,
            timeout=300,
            cwd=str(REPO_ROOT),
        )
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        if result.returncode != 0:
            return f"REPLAY FAILED (exit code {result.returncode})\n--- stdout ---\n{out}\n--- stderr ---\n{err}"
        return f"REPLAY OK\n{out}" + (f"\n--- stderr ---\n{err}" if err else "")
    except subprocess.TimeoutExpired:
        return f"ERROR: replay of '{name}' exceeded 5-minute timeout."
    except Exception as e:
        return f"ERROR running replay: {type(e).__name__}: {e}"


if __name__ == "__main__":
    mcp.run()
