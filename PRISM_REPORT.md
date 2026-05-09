# Prism — Architecture & Implementation Report

**Date:** April 2026
**Target Architecture:** Voice-First Agentic UI

## 1. Executive Summary
The project formerly known as "Bannu" has been fully rebranded to **Prism**. Prism is designed as a secure, local, voice-first AI assistant wrapping the Open Interpreter API with a React/HTML5 GUI and Python FastAPI backend over WebSockets.

## 2. Dream Mode Integrations
As requested, the core brain and voice engines have been drastically upgraded.

### NVIDIA Magpie TTS (Text-to-Speech)
To eliminate the robotic "macOS" system voice and provide a high-tier JARVIS-like experience:
- Python (`server.py`) now intercepts finalized `stream_chat` text.
- Text is cleaned using Regex to remove Markdown, code structures, and noise.
- A REST API call is triggered to `NVIDIA Magpie` using the injected `NVIDIA_MAGPIE_API_KEY`.
- The streaming Base64 `.wav` buffer is transmitted via secure WebSocket back to `app.js`.
- The browser natively plays this Base64 cloud-rendered audio using Web Audio APIs, bypassing local WebSpeech APIs completely for a radically more human experience.

### Mem0 (Long-Term Vector Memory)
A context-layer has been wrapped around Open Interpreter:
- `mem0` is initialized on startup.
- Every chat message is first vetted through `Memory.search()` to find related past context.
- Historical context is injected into the user's prompt invisibly before the LLM processes it.
- Model text responses are parsed and inserted back into the memory database automatically (`Memory.add()`). 

## 3. The Skills Dashboard
A core request was the ability to control and teach Prism.
- Added a full sliding glass-morphic GUI panel (accessible via the top right corner).
- Features read-outs of Core Capabilities (System, Code, API) and "Upcoming" integrations.
- **Custom Skills Injection:** The dashboard allows real-time insertion of custom prompt behaviors. When a user creates a skill (e.g., "rewrite my prompts"), it saves locally to `localStorage` and injects via WebSocket immediately into Prism's active system prompt.

## 4. Rebranding (Bannu → Prism)
All source code files have been updated:
- `index.html` (Titles, UI elements, Wake Word Instructions)
- `app.js` (Fuzzy matching wake variants upgraded to "Hey Prism", "Hi Prism", etc.)
- `server.py` (Internal system prompt injection and server titles)
- `run.sh` (Terminal splash screens)
- The root working directory was renamed from `bannu` to `Prism`.

## 5. Next Steps for Developer (Git Setup)
This repository has been initialized locally. Because GitHub CLI authentication is restricted in this terminal sandbox, you must push this to your private repository manually:

```bash
# 1. Create a private repository on GitHub (name it "Prism")
# 2. Run these commands inside the Prism folder:
git remote add origin https://github.com/<your-username>/Prism.git
git branch -M main
git push -u origin main
```
