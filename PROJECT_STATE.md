# Screenmate Project State & Context
*Last Updated: 2026-05-09*

## 📌 Project Overview
Screenmate is a local-first Python framework designed to give AI agents "physical" interaction capabilities with a computer. It provides three core abstractions:
- **Eyes (Capture):** Visual perception of the screen.
- **Hands (Actuation):** Ability to move the mouse, type keys, and interact with the OS.
- **Ears (Input Hooks):** Listening for system events and user inputs.

## 🏗 Architecture
- **Core Framework:** Developed in Python.
- **Recording/Replay:** System for capturing agent workflows and replaying them for training or automation.
- **Adapters:** Supports integration with MCP (Model Context Protocol), LangChain, and Open Interpreter.
- **UI/UX:** Includes a web-based GUI (located in the `oi-gui` folder) for monitoring and interacting with agent sessions.

## ✅ Current Implementation Status
- [x] Basic framework architecture implemented.
- [x] Eyes/Hands/Ears core modules functional.
- [x] Adapter layer for external LLM frameworks established.
- [x] Web GUI foundation provided via `oi-gui`.
- [x] Workflow recording and replay mechanisms in place.

## 📄 Source Context
### README Summary:
     1|# Screenmate - Macros inspired skill
     2|
     3|> **Eyes, hands, and ears for AI agents.**
     4|> Record a human workflow once. Let any agent (OpenClaw, Claude Desktop, Cursor, LangChain) replay it on command.
     5|
     6|`screenmate` is a small, local-first Python package that gives any AI agent the four senses it needs to operate a real computer:
     7|
     8|| Module | Sense | Backed by |
     9||---|---|---|
    10|| `Eyes` | screen capture + change detection | `mss` + `imagehash` |
    11|| `Hands` | mouse + keyboard actuation | `pyautogui` |
    12|| `Ears` | global OS input hooks | `pynput` |
    13|| `Skills` | record / save / replay workflows | local JSON |
    14|
    15|**Why it exists.** Every "AI watches your screen" demo today re-implements the same five primitives. screenmate is just those five primitives, factored once, with adapters so you can plug them into any agent host you already use.
    16|
    17|---
    18|
    19|## The core insight
    20|
...

### PRISM Report Summary:
     1|# Prism — Architecture & Implementation Report
     2|
     3|**Date:** April 2026
     4|**Target Architecture:** Voice-First Agentic UI
     5|
     6|## 1. Executive Summary
     7|The project formerly known as "Bannu" has been fully rebranded to **Prism**. Prism is designed as a secure, local, voice-first AI assistant wrapping the Open Interpreter API with a React/HTML5 GUI and Python FastAPI backend over WebSockets.
     8|
     9|## 2. Dream Mode Integrations
    10|As requested, the core brain and voice engines have been drastically upgraded.
    11|
    12|### NVIDIA Magpie TTS (Text-to-Speech)
    13|To eliminate the robotic "macOS" system voice and provide a high-tier JARVIS-like experience:
    14|- Python (`server.py`) now intercepts finalized `stream_chat` text.
    15|- Text is cleaned using Regex to remove Markdown, code structures, and noise.
    16|- A REST API call is triggered to `NVIDIA Magpie` using the injected `NVIDIA_MAGPIE_API_KEY`.
    17|- The streamin...

## 🚀 Next Steps & Roadmap
- [ ] Enhance Vision capabilities (better screen parsing).
- [ ] Expand adapter library for more LLM providers.
- [ ] Refine GUI interactions and session management.
- [ ] Optimize recording/replay for complex, multi-step workflows.

---
*This document serves as the consolidated context for Git synchronization and future agent handoffs.*
