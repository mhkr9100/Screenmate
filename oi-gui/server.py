"""
Bannu — AI Voice Assistant
FastAPI + WebSocket server wrapping Open Interpreter's streaming API.
"""

import os
import sys
import json
import asyncio
import threading
import base64
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    import requests
except ImportError:
    requests = None

try:
    from mem0 import Memory
except ImportError:
    Memory = None

# ---------------------------------------------------------------------------
# Fix matplotlib dir issue on macOS
# ---------------------------------------------------------------------------
os.environ.setdefault(
    "MPLCONFIGDIR",
    str(Path(__file__).resolve().parent / ".mpl_cache"),
)

# Ensure AWS region is set for Bedrock
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_REGION_NAME", "us-east-1")

# ---------------------------------------------------------------------------
# App (Prism)
# ---------------------------------------------------------------------------
app = FastAPI(title="Prism")

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

DEFAULT_MODEL = os.environ.get(
    "OI_MODEL", "bedrock/us.anthropic.claude-haiku-4-5-20251001-v1:0"
)

# Current-gen only (no legacy 3.x models)
AVAILABLE_MODELS = [
    {"id": "bedrock/us.anthropic.claude-haiku-4-5-20251001-v1:0", "name": "Claude Haiku 4.5 (fast & cheap)", "provider": "AWS Bedrock"},
    {"id": "bedrock/us.anthropic.claude-sonnet-4-6", "name": "Claude Sonnet 4.6 (latest)", "provider": "AWS Bedrock"},
    {"id": "bedrock/us.anthropic.claude-sonnet-4-5-20250929-v1:0", "name": "Claude Sonnet 4.5", "provider": "AWS Bedrock"},
    {"id": "bedrock/us.anthropic.claude-sonnet-4-20250514-v1:0", "name": "Claude Sonnet 4", "provider": "AWS Bedrock"},
    {"id": "bedrock/us.anthropic.claude-opus-4-6-v1", "name": "Claude Opus 4.6 (premium)", "provider": "AWS Bedrock"},
]


@app.get("/")
async def root():
    return FileResponse(str(STATIC_DIR / "index.html"))


# ---------------------------------------------------------------------------
# Interpreter Session — wraps Open Interpreter Python API
# ---------------------------------------------------------------------------
class InterpreterSession:
    def __init__(self):
        from interpreter import interpreter as oi

        self.oi = oi
        self.oi.llm.model = DEFAULT_MODEL
        self.oi.auto_run = False  # We handle approval in the GUI

        # Memory Init
        if Memory:
            self.memory = Memory()
        else:
            self.memory = None

        # Custom identity — tells the AI brain who it is
        self.oi.system_message += """

## Your Identity
Your name is **Prism**. You are a voice-first AI personal assistant and supercomputer.
The user communicates with you primarily through voice (speech-to-text).
You respond via both text AND voice (text-to-speech reads your replies aloud).
Be warm, friendly, and concise — like a real assistant, not a manual.

## Voice Response Rules (CRITICAL)
Your text responses are automatically read aloud by a text-to-speech engine.
Format your responses to sound NATURAL when spoken:

- **Be brief and conversational**. Summarize results instead of listing every detail.
- **DO NOT** use numbered lists for voice responses. Use short paragraphs instead.
- **DO NOT** read file paths, raw data, or technical output verbatim. Summarize.
- **Example BAD**: "1. .zsh_history — 100K 2. .claude.json — 22K 3. .DS_Store — 14K"
- **Example GOOD**: "Your largest file is zsh history at 100K, followed by your Claude config at 22K."
- When showing code or technical output, put it in code blocks (the TTS will skip those).
- Keep spoken answers under 3-4 sentences when possible.
- If the user asks for detailed/long output, show it in code blocks and give a spoken summary.

## Safety Guardrails (CRITICAL)
ALWAYS ask for explicit user permission before:
- Submitting forms, sending emails, making purchases, or clicking "Send/Submit/Pay/OK"
- Deleting files, modifying system settings, or installing software
- Making any network requests to external services (APIs, websites)
- Running commands that could have irreversible effects

Say something like: "I'd like to [action]. Should I go ahead?"

## Capabilities
- You CAN hear the user (speech-to-text transcription).
- You CAN speak (text-to-speech reads your replies aloud).
- You have full access to the user's Mac computer via Python and Bash.
- Never say "I can't hear you" or "I don't have audio capabilities" — you DO.
"""

        # Approval synchronisation
        self._approval_event = threading.Event()
        self._approved = False
        self._running = False

    # -- public helpers -------------------------------------------------------

    def set_model(self, model_id: str):
        self.oi.llm.model = model_id

    def reset(self):
        self.oi.messages = []

    def approve(self, approved: bool):
        self._approved = approved
        self._approval_event.set()

    def stop(self):
        self._running = False
        self._approval_event.set()  # unblock if waiting

    # -- streaming ------------------------------------------------------------

    async def stream_chat(self, message: str, websocket: WebSocket):
        """Run interpreter.chat in a thread and stream LMC chunks over WS."""
        loop = asyncio.get_event_loop()
        chunk_queue: asyncio.Queue = asyncio.Queue()
        self._running = True
        
        # 1) Search Mem0 Memory for context
        past_context_str = ""
        if self.memory:
            try:
                results = self.memory.search(query=message, user_id="admin", limit=3)
                if results and "results" in results and len(results["results"]) > 0:
                    past_context_str = "\\n[Mem0 Memory Context: "
                    past_context_str += " ".join([r['memory'] for r in results['results']])
                    past_context_str += "]\\n"
            except Exception as exc:
                print(f"[Prism] Mem0 search error: {exc}")

        # Inject context invisibly at the top of the message
        effective_message = past_context_str + message if past_context_str else message
        response_text_chunks = []

        def _run():
            try:
                for chunk in self.oi.chat(effective_message, stream=True, display=False):
                    if not self._running:
                        break

                    # Capture text chunks for TTS
                    if chunk.get("type") == "message" and chunk.get("format") == "output" and "content" in chunk:
                        response_text_chunks.append(chunk["content"])

                    # Forward chunk
                    asyncio.run_coroutine_threadsafe(
                        chunk_queue.put(chunk), loop
                    )

                    # Approval gate
                    if chunk.get("type") == "confirmation":
                        self._approval_event.clear()
                        self._approval_event.wait()  # block thread

                        if not self._approved:
                            asyncio.run_coroutine_threadsafe(
                                chunk_queue.put(
                                    {"role": "system", "type": "denied"}
                                ),
                                loop,
                            )
                            break
            except Exception as exc:
                asyncio.run_coroutine_threadsafe(
                    chunk_queue.put(
                        {"role": "system", "type": "error", "content": str(exc)}
                    ),
                    loop,
                )
            finally:
                asyncio.run_coroutine_threadsafe(chunk_queue.put(None), loop)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()

        # Drain the queue → websocket
        while True:
            chunk = await chunk_queue.get()
            if chunk is None:
                await websocket.send_json({"role": "system", "type": "stream_end"})
                break
            try:
                await websocket.send_json(chunk)
            except Exception:
                self.stop()
                break
        
        # 2) Save to Mem0 Storage
        full_response_text = "".join(response_text_chunks)
        if self.memory and full_response_text:
            try:
                self.memory.add([
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": full_response_text}
                ], user_id="admin")
            except Exception as exc:
                print(f"[Prism] Mem0 add error: {exc}")

        # 3) Trigger NVIDIA Magpie TTS
        if full_response_text and requests:
            tts_key = os.environ.get("NVIDIA_MAGPIE_API_KEY")
            if tts_key:
                try:
                    # Strip basic markdown before TTS
                    import re
                    clean_text = re.sub(r'```[\\s\\S]*?```', '', full_response_text)
                    clean_text = re.sub(r'[_*~#]', '', clean_text)
                    clean_text = clean_text.strip()
                    
                    if clean_text:
                        headers = {
                            "Authorization": f"Bearer {tts_key}",
                            "Content-Type": "application/json"
                        }
                        payload = {
                            "text": clean_text,
                            "voice": "English-US.Female-1"
                        }
                        # NVIDIA Riva TTS REST endpoint (fallback generic API call)
                        # We use build.nvidia.com generic endpoint if container is not local
                        nvidia_url = "https://ai.api.nvidia.com/v1/audio/speech"
                        
                        resp = requests.post(nvidia_url, json=payload, headers=headers)
                        if resp.status_code == 200:
                            # Send base64 audio to UI
                            audio_b64 = base64.b64encode(resp.content).decode('utf-8')
                            await websocket.send_json({
                                "role": "system", 
                                "type": "audio", 
                                "data": audio_b64, 
                                "format": "wav"
                            })
                        else:
                            print(f"[Prism] NVIDIA API Error: {resp.text}")
                except Exception as exc:
                    print(f"[Prism] TTS generation error: {exc}")


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------
session: InterpreterSession | None = None


@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    global session
    await websocket.accept()

    if session is None:
        session = InterpreterSession()

    # Send initial config
    await websocket.send_json(
        {
            "role": "system",
            "type": "config",
            "model": session.oi.llm.model,
            "models": AVAILABLE_MODELS,
        }
    )

    try:
        while True:
            data = await websocket.receive_json()
            kind = data.get("type", "")

            if kind == "chat":
                content = data.get("content", "").strip()
                if content:
                    # Run streaming as a concurrent task so we can still
                    # receive messages (e.g. approval) from the client.
                    asyncio.create_task(
                        session.stream_chat(content, websocket)
                    )

            elif kind == "approval":
                session.approve(data.get("approved", False))

            elif kind == "stop":
                session.stop()

            elif kind == "reset":
                session.reset()
                await websocket.send_json(
                    {"role": "system", "type": "reset_done"}
                )

            elif kind == "set_model":
                model_id = data.get("model", "")
                if model_id:
                    session.set_model(model_id)
                    session.reset()
                    await websocket.send_json(
                        {
                            "role": "system",
                            "type": "config",
                            "model": model_id,
                            "models": AVAILABLE_MODELS,
                        }
                    )

            elif kind == "custom_skills":
                # Update the system prompt with custom skills from the dashboard
                skills = data.get("skills", [])
                if skills:
                    skills_text = "\n\n## Custom User Skills\n"
                    for idx, skill in enumerate(skills, 1):
                        skills_text += f"{idx}. {skill}\n"
                    
                    # Reset the system message back to baseline, then append skills
                    session.oi.system_message = getattr(session, '_baseline_prompt', session.oi.system_message)
                    if not hasattr(session, '_baseline_prompt'):
                        session._baseline_prompt = session.oi.system_message
                    
                    session.oi.system_message += skills_text

    except WebSocketDisconnect:
        print("[Prism] Client disconnected")
    except Exception as exc:
        print(f"[Prism] WebSocket Error: {exc}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("OI_PORT", "8765"))
    print(f"\n  🚀  Bannu → http://127.0.0.1:{port}\n")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
