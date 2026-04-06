/* =================================================================
   Bannu — AI Voice Assistant
   WebSocket client, streaming renderer, code approval, and voice.
   ================================================================= */

(() => {
    "use strict";

    // --- DOM refs ---
    const $messages     = document.getElementById("messages");
    const $welcome      = document.getElementById("welcome");
    const $input        = document.getElementById("userInput");
    const $sendBtn      = document.getElementById("sendBtn");
    const $newChatBtn   = document.getElementById("newChatBtn");
    const $modelBtn     = document.getElementById("modelBtn");
    const $modelName    = document.getElementById("modelName");
    const $modelDrop    = document.getElementById("modelDropdown");
    const $modelSel     = document.getElementById("modelSelector");
    const $connDot      = document.getElementById("connectionDot");
    const $chatArea     = document.getElementById("chatArea");
    const $micBtn       = document.getElementById("micBtn");
    const $voiceStatus  = document.getElementById("voiceStatus");
    const $voiceText    = document.getElementById("voiceStatusText");

    // --- State ---
    let ws = null;
    let isStreaming = false;
    let currentModel = "";
    let models = [];

    // Streaming assistant state
    let activeGroup    = null;
    let activeBubble   = null;
    let activeCodeEl   = null;
    let activeCodeText = "";
    let activeCodeLang = "";
    let activeConsole  = null;
    let activeConsolePre = null;

    // Accumulate full assistant text for TTS
    let fullResponseText = "";

    // ================================================================
    // Voice Engine — Web Speech API STT + SpeechSynthesis TTS
    // ================================================================
    class VoiceEngine {
        constructor() {
            this.enabled = false;       // mic on/off
            this.isListening = false;   // recognition active
            this.isAwake = false;       // wake word detected
            this.isSpeaking = false;    // TTS playing
            this.recognition = null;
            this.synth = window.speechSynthesis || null;
            // Expanded fuzzy matching list for "Hey Prism"
            this.wakeVariants = [
                "hey prism", "hey prison", "hey pre-sum", "hi prism", "hello prism",
                "hey presim", "hey present", "a prism", "hay prism", "hey chism"
            ];
            this._restartTimer = null;
            this._initRecognition();
        }

        _initRecognition() {
            const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SR) {
                console.warn("[Prism Voice] Web Speech API not supported in this browser.");
                return;
            }

            this.recognition = new SR();
            this.recognition.continuous = true;
            this.recognition.interimResults = true;
            this.recognition.lang = "en-US";
            this.recognition.maxAlternatives = 1;

            this.recognition.onresult = (event) => {
                for (let i = event.resultIndex; i < event.results.length; i++) {
                    const result = event.results[i];
                    const transcript = result[0].transcript.toLowerCase().trim();

                    if (result.isFinal) {
                        this._handleFinal(transcript);
                    } else {
                        this._handleInterim(transcript);
                    }
                }
            };

            this.recognition.onend = () => {
                this.isListening = false;
                // Auto-restart if we're supposed to be listening
                if (this.enabled && !this.isSpeaking) {
                    this._restartTimer = setTimeout(() => this._startRecognition(), 200);
                }
            };

            this.recognition.onerror = (event) => {
                if (event.error === "no-speech" || event.error === "aborted") {
                    // Normal — just let onend restart
                } else {
                    console.warn("[Prism Voice] Error:", event.error);
                }
            };
        }

        _findWakeWord(transcript) {
            // Returns { found: true/false, endIndex: position after wake word }
            for (const variant of this.wakeVariants) {
                const idx = transcript.indexOf(variant);
                if (idx !== -1) {
                    return { found: true, endIndex: idx + variant.length };
                }
            }
            return { found: false, endIndex: -1 };
        }

        _handleInterim(transcript) {
            if (!this.isAwake && this._findWakeWord(transcript).found) {
                this.isAwake = true;
                this._setUIState("active");
            }
        }

        _handleFinal(transcript) {
            const wake = this._findWakeWord(transcript);

            if (this.isAwake || wake.found) {
                // Extract the command (text after wake word)
                let command = transcript;
                if (wake.found) {
                    command = transcript.substring(wake.endIndex).trim();
                }

                this.isAwake = false;

                if (command && command.length > 1) {
                    console.log("[Prism Voice] Command:", command);
                    this._setUIState("processing");
                    sendVoiceMessage(command);
                } else {
                    // Just the wake word, wait for next phrase
                    this.isAwake = true;
                    this._setUIState("active");
                }
            }
            // If no wake word, ignore (passive listening)
        }

        speak(text) {
            // NVIDIA remote TTS is handling audio now. This is a local fallback.
            if (!this.synth || !text.trim()) return Promise.resolve();

            // Clean text for TTS — remove markdown, code blocks, HTML
            const clean = this._cleanForTTS(text);
            if (!clean) return Promise.resolve();

            return new Promise((resolve) => {
                // Pause listening while speaking (avoid feedback loop)
                this.isSpeaking = true;
                this._stopRecognition();
                this._setUIState("speaking");

                const utterance = new SpeechSynthesisUtterance(clean);
                utterance.rate = 1.0;   // natural pace
                utterance.pitch = 1.05; // slightly warmer

                // Pick the best available voice — macOS premium voices ranked
                const voices = this.synth.getVoices();
                const preferredNames = [
                    "Zoe",          // macOS premium — very natural
                    "Samantha",     // macOS premium — clear and warm
                    "Karen",        // macOS premium — Australian, natural
                    "Daniel",       // macOS premium — British male
                    "Moira",        // macOS premium — Irish female
                    "Tessa",        // macOS premium — South African
                    "Google UK English Female",
                    "Google US English",
                ];

                let bestVoice = null;
                for (const name of preferredNames) {
                    const match = voices.find(v => v.name.includes(name));
                    if (match) {
                        bestVoice = match;
                        break;
                    }
                }
                // Fallback: any English local voice
                if (!bestVoice) {
                    bestVoice = voices.find(v =>
                        v.lang.startsWith("en") && v.localService
                    );
                }
                if (bestVoice) utterance.voice = bestVoice;

                utterance.onend = () => {
                    this.isSpeaking = false;
                    if (this.enabled) {
                        this._startRecognition();
                        this._setUIState("listening");
                    }
                    resolve();
                };

                utterance.onerror = () => {
                    this.isSpeaking = false;
                    if (this.enabled) {
                        this._startRecognition();
                        this._setUIState("listening");
                    }
                    resolve();
                };

                this.synth.speak(utterance);
            });
        }

        _cleanForTTS(text) {
            return text
                .replace(/```[\s\S]*?```/g, "")                       // remove code blocks entirely
                .replace(/`[^`]+`/g, "")                               // inline code
                .replace(/\[([^\]]+)\]\([^\)]+\)/g, "$1")              // links → just text
                .replace(/^[\s]*[-*]\s+/gm, "")                        // bullet points
                .replace(/^[\s]*\d+\.\s+/gm, "")                       // numbered lists (1. 2. 3.)
                .replace(/[#*_~>|]/g, "")                              // markdown chars
                .replace(/<[^>]+>/g, "")                               // HTML tags
                .replace(/\/[\w./\-]+/g, "")                            // file paths
                .replace(/[\u{1F300}-\u{1F9FF}]/gu, "")                 // emojis
                .replace(/—/g, ", ")                                    // em dash → comma
                .replace(/\n{2,}/g, ". ")                              // paragraphs → periods
                .replace(/\n/g, " ")                                   // newlines → spaces
                .replace(/\s{2,}/g, " ")                               // collapse spaces
                .replace(/\.{2,}/g, ".")                               // collapse dots
                .trim();
        }

        enable() {
            if (!this.recognition) {
                alert("Your browser doesn't support voice input. Try Chrome or Edge.");
                return;
            }
            this.enabled = true;
            this._startRecognition();
            this._setUIState("listening");
            $micBtn.classList.remove("muted");
            $micBtn.classList.add("listening");
        }

        disable() {
            this.enabled = false;
            this.isAwake = false;
            this._stopRecognition();
            this._setUIState("off");
            $micBtn.classList.add("muted");
            $micBtn.classList.remove("listening", "active");
            console.log("[Prism Voice] Disabled");
        }

        toggle() {
            if (this.enabled) {
                this.disable();
            } else {
                this.enable();
            }
        }

        _startRecognition() {
            if (!this.recognition || this.isListening) return;
            clearTimeout(this._restartTimer);
            try {
                this.recognition.start();
                this.isListening = true;
            } catch (e) {
                // Already started
            }
        }

        _stopRecognition() {
            if (!this.recognition || !this.isListening) return;
            clearTimeout(this._restartTimer);
            try {
                this.recognition.stop();
                this.isListening = false;
            } catch (e) {}
        }

        _setUIState(state) {
            // Update voice status bar
            $voiceStatus.classList.remove("active", "speaking");
            $micBtn.classList.remove("listening", "active");

            switch (state) {
                case "listening":
                    $voiceText.textContent = 'Say "Hey Prism"';
                    $micBtn.classList.add("listening");
                    break;
                case "active":
                    $voiceText.textContent = "Listening...";
                    $voiceStatus.classList.add("active");
                    $micBtn.classList.add("active");
                    break;
                case "processing":
                    $voiceText.textContent = "Thinking...";
                    $micBtn.classList.add("listening");
                    break;
                case "speaking":
                    $voiceText.textContent = "Prism is speaking...";
                    $voiceStatus.classList.add("speaking");
                    break;
                case "off":
                    $voiceText.textContent = "Voice off — click mic to enable";
                    break;
            }
        }

        playRemoteAudio(base64Data, format="wav") {
            return new Promise((resolve) => {
                this.isSpeaking = true;
                this._stopRecognition();
                this._setUIState("speaking");
                
                const audio = new Audio(`data:audio/${format};base64,${base64Data}`);
                audio.onended = () => {
                    this.isSpeaking = false;
                    if (this.enabled) {
                        this._startRecognition();
                        this._setUIState("listening");
                    }
                    resolve();
                };
                audio.onerror = (e) => {
                    console.error("[Prism Voice] Remote Audio error", e);
                    this.isSpeaking = false;
                    if (this.enabled) this._setUIState("listening");
                    resolve();
                };
                audio.play().catch(e => {
                    console.error("[Prism Voice] Play promise error", e);
                    this.isSpeaking = false;
                    resolve();
                });
            });
        }
    }

    const voice = new VoiceEngine();

    // ================================================================
    // WebSocket
    // ================================================================
    function connect() {
        const proto = location.protocol === "https:" ? "wss" : "ws";
        ws = new WebSocket(`${proto}://${location.host}/ws`);

        ws.onopen = () => {
            $connDot.classList.add("connected");
            $connDot.title = "Connected";
            console.log("[Prism] Connected");
        };

        ws.onclose = () => {
            $connDot.classList.remove("connected");
            $connDot.title = "Disconnected — reconnecting…";
            console.warn("[Prism] Disconnected, retrying in 2s");
            setTimeout(connect, 2000);
        };

        ws.onerror = () => ws.close();

        ws.onmessage = (evt) => {
            let chunk;
            try { chunk = JSON.parse(evt.data); } catch { return; }
            handleChunk(chunk);
        };
    }

    function send(obj) {
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify(obj));
        }
    }

    // ================================================================
    // Chunk Handler
    // ================================================================
    function handleChunk(c) {
        const role = c.role;
        const type = c.type;
        const fmt  = c.format;

        // ---- System messages ----
        if (role === "system") {
            if (type === "config") {
                currentModel = c.model || "";
                models = c.models || [];
                $modelName.textContent = shortModelName(currentModel);
                buildModelDropdown();
            } else if (type === "stream_end") {
                finaliseStream();
            } else if (type === "denied") {
                appendSystemMsg("⚠ Code execution denied by user.", "denied");
                finaliseStream();
            } else if (type === "error") {
                appendSystemMsg("⚠ Error: " + (c.content || "Unknown error"), "error");
                finaliseStream();
            } else if (type === "reset_done") {
                clearChat();
            } else if (type === "audio" && c.data) {
                // Play remote base64 audio
                voice.playRemoteAudio(c.data, c.format);
            }
            return;
        }

        // ---- Assistant messages ----
        if (role === "assistant") {
            if (type === "message") {
                if (c.start) {
                    ensureAssistantGroup();
                } else if (c.end) {
                    if (activeBubble && activeBubble._mdRaw) {
                        const rendered = renderMarkdown(activeBubble._mdRaw);
                        const textSpan = activeBubble.querySelector(".msg-text");
                        if (textSpan) textSpan.innerHTML = rendered;
                    }
                } else if (c.content) {
                    ensureAssistantGroup();
                    appendAssistantText(c.content);
                    fullResponseText += c.content;
                }
            } else if (type === "code") {
                if (c.start) {
                    ensureAssistantGroup();
                    activeCodeLang = fmt || "python";
                    activeCodeText = "";
                    activeCodeEl = beginCodeBlock(activeCodeLang);
                } else if (c.end) {
                    finishCodeBlock();
                } else if (c.content != null) {
                    activeCodeText += c.content;
                    if (activeCodeEl) activeCodeEl.textContent = activeCodeText;
                }
            }
            return;
        }

        // ---- Computer messages ----
        if (role === "computer") {
            if (type === "confirmation") {
                showApprovalBar(c.content);
            } else if (type === "console") {
                if (c.start) {
                    ensureAssistantGroup();
                    const { wrapper, pre } = beginConsoleOutput();
                    activeConsole = wrapper;
                    activeConsolePre = pre;
                } else if (c.end) {
                    if (activeConsole) {
                        const dot = activeConsole.querySelector(".dot-green");
                        if (dot) dot.remove();
                    }
                    activeConsole = null;
                    activeConsolePre = null;
                } else if (fmt === "output" && c.content) {
                    if (activeConsolePre) {
                        activeConsolePre.textContent += c.content;
                        scrollToBottom();
                    }
                }
            }
            return;
        }
    }

    // ================================================================
    // Renderers
    // ================================================================

    function ensureAssistantGroup() {
        if (activeGroup) return;
        hideWelcome();
        removeTypingIndicator();

        activeGroup = document.createElement("div");
        activeGroup.className = "message assistant";

        const avatar = document.createElement("div");
        avatar.className = "avatar";
        avatar.textContent = "●";
        activeGroup.appendChild(avatar);

        activeBubble = document.createElement("div");
        activeBubble.className = "bubble";
        activeBubble._mdRaw = "";
        activeGroup.appendChild(activeBubble);

        $messages.appendChild(activeGroup);
        scrollToBottom();
    }

    function appendAssistantText(text) {
        if (!activeBubble) return;
        activeBubble._mdRaw = (activeBubble._mdRaw || "") + text;

        let span = activeBubble.querySelector(".msg-text");
        if (!span) {
            span = document.createElement("span");
            span.className = "msg-text";
            activeBubble.appendChild(span);
        }
        span.textContent = activeBubble._mdRaw;
        scrollToBottom();
    }

    function beginCodeBlock(lang) {
        if (!activeBubble) return null;

        const wrapper = document.createElement("div");
        wrapper.className = "code-block";

        const header = document.createElement("div");
        header.className = "code-header";

        const langSpan = document.createElement("span");
        langSpan.className = "code-lang";
        langSpan.textContent = lang;
        header.appendChild(langSpan);

        const copyBtn = document.createElement("button");
        copyBtn.className = "copy-btn";
        copyBtn.textContent = "Copy";
        copyBtn.onclick = () => {
            navigator.clipboard.writeText(activeCodeText || "").then(() => {
                copyBtn.textContent = "Copied!";
                copyBtn.classList.add("copied");
                setTimeout(() => {
                    copyBtn.textContent = "Copy";
                    copyBtn.classList.remove("copied");
                }, 2000);
            });
        };
        header.appendChild(copyBtn);
        wrapper.appendChild(header);

        const pre = document.createElement("pre");
        const code = document.createElement("code");
        code.className = `language-${lang}`;
        pre.appendChild(code);
        wrapper.appendChild(pre);

        activeBubble.appendChild(wrapper);
        scrollToBottom();
        return code;
    }

    function finishCodeBlock() {
        if (activeCodeEl) {
            try { hljs.highlightElement(activeCodeEl); } catch {}
        }
        activeCodeEl = null;
    }

    function showApprovalBar(codeInfo) {
        if (!activeBubble) return;

        const bar = document.createElement("div");
        bar.className = "approval-bar";

        const label = document.createElement("span");
        label.className = "label";
        label.textContent = "Run this code?";
        bar.appendChild(label);

        const denyBtn = document.createElement("button");
        denyBtn.className = "deny-btn";
        denyBtn.textContent = "Deny";
        denyBtn.onclick = () => {
            send({ type: "approval", approved: false });
            bar.remove();
            appendSystemMsg("⚠ Execution denied.", "denied");
        };
        bar.appendChild(denyBtn);

        const approveBtn = document.createElement("button");
        approveBtn.className = "approve-btn";
        approveBtn.textContent = "▶ Run";
        approveBtn.onclick = () => {
            send({ type: "approval", approved: true });
            bar.remove();
        };
        bar.appendChild(approveBtn);

        activeBubble.appendChild(bar);
        scrollToBottom();
    }

    function beginConsoleOutput() {
        if (!activeBubble) return { wrapper: null, pre: null };

        const wrapper = document.createElement("div");
        wrapper.className = "console-output";

        const header = document.createElement("div");
        header.className = "console-header";
        const dot = document.createElement("span");
        dot.className = "dot-green";
        header.appendChild(dot);
        const txt = document.createElement("span");
        txt.textContent = "Output";
        header.appendChild(txt);
        wrapper.appendChild(header);

        const pre = document.createElement("pre");
        wrapper.appendChild(pre);

        activeBubble.appendChild(wrapper);
        scrollToBottom();
        return { wrapper, pre };
    }

    function appendSystemMsg(text, cls) {
        const div = document.createElement("div");
        div.className = "system-msg" + (cls ? " " + cls : "");
        div.textContent = text;
        $messages.appendChild(div);
        scrollToBottom();
    }

    function addTypingIndicator() {
        removeTypingIndicator();
        const div = document.createElement("div");
        div.className = "typing-indicator";
        div.id = "typingIndicator";
        for (let i = 0; i < 3; i++) {
            const dot = document.createElement("span");
            dot.className = "typing-dot";
            div.appendChild(dot);
        }
        $messages.appendChild(div);
        scrollToBottom();
    }

    function removeTypingIndicator() {
        const el = document.getElementById("typingIndicator");
        if (el) el.remove();
    }

    function finaliseStream() {
        isStreaming = false;

        // Speak the response if voice is enabled
        if (voice.enabled && fullResponseText.trim()) {
            voice.speak(fullResponseText);
        }

        fullResponseText = "";
        activeGroup = null;
        activeBubble = null;
        activeCodeEl = null;
        activeCodeText = "";
        activeCodeLang = "";
        activeConsole = null;
        activeConsolePre = null;
        removeTypingIndicator();
        setInputEnabled(true);
    }

    // ================================================================
    // User Actions
    // ================================================================

    function sendMessage() {
        const text = $input.value.trim();
        if (!text || isStreaming) return;

        hideWelcome();
        appendUserBubble(text);

        isStreaming = true;
        fullResponseText = "";
        setInputEnabled(false);
        addTypingIndicator();

        send({ type: "chat", content: text });
        $input.value = "";
        autoResizeInput();
    }

    function sendVoiceMessage(text) {
        if (!text || isStreaming) return;

        hideWelcome();
        appendUserBubble(text, true); // true = from voice

        isStreaming = true;
        fullResponseText = "";
        setInputEnabled(false);
        addTypingIndicator();

        send({ type: "chat", content: text });
    }

    function appendUserBubble(text, fromVoice = false) {
        const msg = document.createElement("div");
        msg.className = "message user";
        const bubble = document.createElement("div");
        bubble.className = "bubble";
        bubble.textContent = text;
        if (fromVoice) {
            const badge = document.createElement("div");
            badge.className = "voice-badge";
            badge.textContent = "🎤 voice";
            bubble.appendChild(badge);
        }
        msg.appendChild(bubble);
        $messages.appendChild(msg);
        scrollToBottom();
    }

    function resetChat() {
        send({ type: "reset" });
    }

    function clearChat() {
        $messages.innerHTML = "";
        $messages.appendChild($welcome);
        $welcome.style.display = "";
        finaliseStream();
    }

    // ================================================================
    // Model Selector
    // ================================================================

    function shortModelName(id) {
        const entry = models.find(m => m.id === id);
        return entry ? entry.name : id.split("/").pop().split(".").slice(0, 3).join(".");
    }

    function buildModelDropdown() {
        $modelDrop.innerHTML = "";
        models.forEach(m => {
            const opt = document.createElement("div");
            opt.className = "model-option" + (m.id === currentModel ? " active" : "");

            const name = document.createElement("div");
            name.className = "model-opt-name";
            name.textContent = m.name;
            opt.appendChild(name);

            const prov = document.createElement("div");
            prov.className = "model-opt-provider";
            prov.textContent = m.provider;
            opt.appendChild(prov);

            opt.onclick = () => {
                send({ type: "set_model", model: m.id });
                $modelSel.classList.remove("open");
            };
            $modelDrop.appendChild(opt);
        });
    }

    $modelBtn.onclick = (e) => {
        e.stopPropagation();
        $modelSel.classList.toggle("open");
    };
    document.addEventListener("click", () => $modelSel.classList.remove("open"));

    // ================================================================
    // Helpers
    // ================================================================

    function hideWelcome() {
        if ($welcome) $welcome.style.display = "none";
    }

    function scrollToBottom() {
        requestAnimationFrame(() => {
            $chatArea.scrollTop = $chatArea.scrollHeight;
        });
    }

    function setInputEnabled(enabled) {
        $input.disabled = !enabled;
        $sendBtn.disabled = !enabled || !$input.value.trim();
        if (enabled) $input.focus();
    }

    function autoResizeInput() {
        $input.style.height = "auto";
        $input.style.height = Math.min($input.scrollHeight, 160) + "px";
    }

    function renderMarkdown(raw) {
        if (typeof marked !== "undefined") {
            marked.setOptions({
                breaks: true,
                gfm: true,
            });
            return marked.parse(raw);
        }
        return raw.replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\n/g, "<br>");
    }

    // ================================================================
    // Event listeners
    // ================================================================

    // Send on Enter
    $input.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    // Enable / disable send btn
    $input.addEventListener("input", () => {
        $sendBtn.disabled = !$input.value.trim() || isStreaming;
        autoResizeInput();
    });

    $sendBtn.onclick = sendMessage;
    $newChatBtn.onclick = resetChat;

    // Mic button
    $micBtn.onclick = () => voice.toggle();

    // Hint chip clicks
    document.querySelectorAll(".hint-chip").forEach(chip => {
        chip.addEventListener("click", () => {
            $input.value = chip.dataset.prompt;
            $input.dispatchEvent(new Event("input"));
            sendMessage();
        });
    });

    // Pre-load voices (some browsers need this)
    if (window.speechSynthesis) {
        window.speechSynthesis.getVoices();
        window.speechSynthesis.onvoiceschanged = () => {
            window.speechSynthesis.getVoices();
        };
    }

    // ================================================================
    // Skills Dashboard
    // ================================================================
    const $skillsBtn     = document.getElementById("skillsBtn");
    const $skillsPanel   = document.getElementById("skillsPanel");
    const $skillsOverlay = document.getElementById("skillsOverlay");
    const $skillsClose   = document.getElementById("skillsClose");
    const $addSkillBtn   = document.getElementById("addSkillBtn");
    const $customInput   = document.getElementById("customSkillInput");
    const $customList    = document.getElementById("customSkillsList");

    let customSkills = JSON.parse(localStorage.getItem("bannu_custom_skills") || "[]");

    function toggleSkillsPanel() {
        const isOpen = $skillsPanel.classList.toggle("open");
        $skillsOverlay.classList.toggle("open", isOpen);
        $skillsBtn.classList.toggle("active", isOpen);
    }

    $skillsBtn.onclick = toggleSkillsPanel;
    $skillsClose.onclick = toggleSkillsPanel;
    $skillsOverlay.onclick = toggleSkillsPanel;

    function saveCustomSkills() {
        localStorage.setItem("bannu_custom_skills", JSON.stringify(customSkills));
    }

    function renderCustomSkills() {
        $customList.innerHTML = "";
        customSkills.forEach((skill, idx) => {
            const item = document.createElement("div");
            item.className = "custom-skill-item";

            const text = document.createElement("span");
            text.textContent = skill.length > 80 ? skill.substring(0, 80) + "…" : skill;
            item.appendChild(text);

            const removeBtn = document.createElement("button");
            removeBtn.className = "skill-remove";
            removeBtn.textContent = "×";
            removeBtn.title = "Remove skill";
            removeBtn.onclick = () => {
                customSkills.splice(idx, 1);
                saveCustomSkills();
                renderCustomSkills();
                // Notify server to update system prompt
                sendCustomSkillsToServer();
            };
            item.appendChild(removeBtn);

            $customList.appendChild(item);
        });
    }

    $addSkillBtn.onclick = () => {
        const text = $customInput.value.trim();
        if (!text) return;

        customSkills.push(text);
        saveCustomSkills();
        renderCustomSkills();
        $customInput.value = "";

        // Notify server
        sendCustomSkillsToServer();
    };

    function sendCustomSkillsToServer() {
        if (customSkills.length > 0) {
            send({
                type: "custom_skills",
                skills: customSkills,
            });
        }
    }

    function getCustomSkillsPrefix() {
        if (customSkills.length === 0) return "";
        return "\n[Custom Skills from user: " +
            customSkills.map((s, i) => `(${i + 1}) ${s}`).join(" ") +
            "]\n\n";
    }

    // Render on load
    renderCustomSkills();

    // ================================================================
    // Boot
    // ================================================================
    connect();

    // Auto-enable voice after a short delay (gives mic permission prompt time)
    setTimeout(() => {
        voice.enable();
    }, 1500);
})();
