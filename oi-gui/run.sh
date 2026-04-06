#!/bin/bash
# Launch Prism — AI Voice Assistant
# Usage: ./run.sh [port]

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Activate the venv
source "$PROJECT_DIR/.venv-oi/bin/activate"

# Optional port override
export OI_PORT="${1:-8765}"

echo ""
echo "  ╔══════════════════════════════════════════════╗"
echo "  ║      🎤  Prism — AI Voice Assistant          ║"
echo "  ╚══════════════════════════════════════════════╝"
echo ""
echo "  Say \"Hey Prism\" to start talking!"
echo ""

# Load environment variables for NVIDIA API keys if they exist
if [ -f "$PROJECT_DIR/.env" ]; then
    export $(cat "$PROJECT_DIR/.env" | xargs)
fi

cd "$SCRIPT_DIR"
python server.py
