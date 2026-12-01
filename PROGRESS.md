# SAMVAD — Build Progress

**Last updated:** 2026-11-25 · maintained by the agent, updated after every work session

> **v1 scope (3-day sprint):** working voice pipeline · two-stage barge-in (acoustic stop + transcript-aware recovery) · backchannel engine (Hinglish/English banks) · escalation sentinel + handoff packet · **human agent takeover loop (desk popup)** · metrics from JSONL events · security hardening · tests.
> **Backlog (post-sprint):** Silero VAD, prosody-based clause detection, LLM fallback for interrupt classification, 30-scenario eval corpus, LLM-written handoff summaries, live Next.js dashboard, Bolna OSS PR (Exotel/Vonage telephony provider).

---

## Overall

```
[███████████████████████████████████████░]  88%
```
*Code, tests, security, docs, diagrams, and UI design applied. Remaining 12% = live-audio runs with real API keys + real metric numbers + demo video.*

| Milestone | Progress | Status |
|---|---|---|
| M0 Environment & scaffold | `██████████ 100%` | ✅ done |
| M1 Voice pipeline skeleton | `██████████ 100%` | ✅ code done · ⏳ live run pending key |
| M2 Dynamics (FSM, barge-in, backchannel) | `████████░░ 80%` | ✅ code+tests · ⏳ live-audio tuning pending |
| M3 Escalation & takeover loop | `████████░░ 80%` | ✅ code+tests · ⏳ live-audio pending |
| M4 Security hardening | `██████████ 100%` | ✅ done, tested |
| M5 Metrics & reporting | `█████████░ 90%` | ✅ code done · ⏳ real numbers pending |
| M6 Presentation (README, diagrams, video) | `████████░░ 80%` | 🔶 UI applied · video + live numbers pending |

---

## M0 — Environment & scaffold ✅

- [x] Project repo at `~/Desktop/samvad`, git-initialized
- [x] Python 3.12 venv via `uv` (Homebrew 3.15 has broken `pyexpat`/`ensurepip` — avoided)
- [x] Deps: fastapi, uvicorn[standard], websockets, httpx, edge-tts, pytest (+py-spy for debugging)
- [x] Repo layout: `server/` (12 modules) · `web/` (caller UI with in-page desk popup) · `tests/` (7 files) · `scripts/report.py`
- [x] `.env.example`, `.gitignore` (never commits `.env`, `logs/`)

## M1 — Voice pipeline skeleton ✅ (live)

- [x] `server/main.py` — FastAPI app, caller WS `/ws`, desk WS `/console`, static serving
- [x] `web/index.html` — mic capture (16k mono PCM, echo-cancellation on), 100ms frames over WS, audio playback queue, live state/transcript/feed
- [x] `server/asr.py` — Groq `whisper-large-v3-turbo` (better on code-mixed Hinglish), PCM→WAV wrapper
- [x] `server/llm.py` — Groq chat, Hinglish-mirroring system prompt, ≤2 short sentences, history cap
- [x] `server/tts.py` — edge-tts streaming (cancel-able mid-word), voice `en-IN-PrabhatNeural`
- [x] `server/vad.py` — energy VAD with hysteresis + adaptive noise floor (Silero = backlog), `pcm_to_wav`
- [x] JSONL event logging wired into every hop (`speech_onset`, `transcript_final`, `turn_latency`, …)
- [ ] **LIVE RUN** — needs `GROQ_API_KEY` in `.env`; then real latency numbers replace estimates

## M2 — Dynamics ✅ (code + tests)

- [x] `server/fsm.py` — turn-taking FSM: `idle → user_speaking → thinking → agent_speaking`; interrupt paths from `agent_speaking` and `thinking`
- [x] **Two-stage barge-in** `server/barge_in.py`
  - [x] Stage 1 (acoustic, ~300ms): 3 consecutive active frames → kill TTS mid-word, measured stop latency
  - [x] Stage 2 (transcript-aware): classify interrupted utterance → `hard_stop` / `noise` (resume remainder via `estimate_remaining`) / `redirect` (new turn)
  - [x] Hinglish keyword files (`arre`, `ruk`, `sunno`… in `server/lexicons.py`)
- [x] **Backchannel engine** `server/backchannel.py` — fires on 400ms mid-utterance pauses only, budget 2/utterance, no consecutive repeats, ≥8 spoken frames required
- [x] **Hinglish tuning** — language detection from Latin-script Hindi markers; separate sound banks (`SOUNDS_HI`: acha/haan/theek hai… vs `SOUNDS_EN`); prompt-level language mirroring from turn 1

## M3 — Escalation & takeover loop ✅ (code + tests)

- [x] `server/escalation.py` — EscalationSentinel (priority: explicit ask > frustration > low confidence), Hinglish frustration lexicon (`bakwas`, `pagal hogaye`, `sunai nahi de raha`…), intent detection, HandoffPacket (trigger, confidence, intent, transcript, summary, `transfer_mode: warm`)
- [x] **Takeover loop** (the packet is consumable, not decorative):
  - [x] Escalation → packet broadcast to desk + held in `PENDING`
  - [x] Desk popup (same tab, "Agent desk" button) reviews formatted packet + suggested opening line
  - [x] `accept` → AI paused (`human_mode`), caller told; caller speech forwarded to desk live
  - [x] Desk types reply → spoken to caller via TTS, marked `[human agent]` in AI history
  - [x] `return_to_ai` → AI resumes with full context; disconnects handled (`caller_left`, `human_left`)
  - [x] Server-side validation: only escalated sessions accepted, only attached desk can speak
- [x] Caller page shows console-style handoff card + "view raw packet" toggle

## M4 — Security hardening ✅ (tested)

- [x] **Secrets**: API keys read once server-side; `safe_summary()` exposes presence flags only; `repr()` scrubbed; no config/env/admin endpoints exist (test-enforced); `.env` outside `web/`, gitignored
- [x] **Auth**: per-run random WS token (`secrets.token_urlsafe`), `compare_digest` check, env-pinnable for tests
- [x] **Abuse limits**: 64KB frame cap, 90s utterance buffer cap, 300-msg/2s rate limiter per connection, malformed-JSON counter → close
- [x] **Errors**: client payloads are generic; no stack traces, no internals
- [x] Server binds `127.0.0.1` by default
- [x] Known v1 limitation (documented): local demo over plain HTTP/WS; production needs TLS + persistent identity

## M5 — Metrics & reporting ✅ (code)

- [x] `server/metrics.py` — p50/p95 percentiles; `barge_in` latency, `turn_latency`, backchannel counts/distinct, handoff triggers, takeover stats (accepted, wait p50, human turns, handbacks)
- [x] `scripts/report.py` — prints the README numbers from any session JSONL
- [ ] **Real numbers** — populate after live-audio sessions (M1 live run)

## M6 — Presentation 🔶 (docs done · UI direction pending)

- [x] README: problem → architecture (mermaid) → components → metrics → security → quickstart
- [x] Mermaid diagrams render natively on GitHub (architecture + FSM + takeover sequence)
- [x] `docs/diagrams/*.eraser` — polished Eraser.io versions for blog/social use
- [x] `docs/handoff-packet.schema.json` — versioned JSON Schema (adoptable artifact)
- [x] `docs/DESIGN.md` — "Midnight Console" design system v1 (color = who is speaking)
- [x] **UI redesign** — applied: "Editorial Warm" (Wispr Flow DNA × shadcn tokens) in `web/index.html`; system documented in `docs/DESIGN.md`
- [ ] Record 60s demo video (interrupt + "arre ruk ruk" + escalation + desk takeover)
- [ ] LinkedIn post (diagram + 3 learnings + 1 number)

---

## Test results (actual run — `pytest tests/ -q`)

```
36 passed in 1.22s
```

| Suite | Tests | What it proves |
|---|---|---|
| test_fsm | 5 | state machine full cycle, barge-in, invalid events ignored |
| test_barge_in | 6 | 3-frame trigger, reset on noise, hard_stop/noise/redirect classification, resume estimation |
| test_backchannel | 6 | pause firing, short-utterance guard, budget 2, no repeats, Hinglish detection |
| test_escalation | 7 | trigger priority, Hinglish frustration, packet structure, intent detection |
| test_metrics | 4 | percentile math, JSONL integrity, README-number aggregation |
| test_security | 4 | secrets never leak, rate limiter trips+recovers, no admin/env/config routes |
| test_integration | 4 | **full takeover saga over real websockets**: talk → barge-in → redirect → noise-resume → escalation → desk accept → human speaks → handback; plus auth/validation denials |

**Integration-test note (worth keeping in the README):** the saga caught a real concurrency bug — the desk operates the caller's session cross-thread, so every caller-session mutation (sends, TTS streaming) is now marshalled onto the caller session's own event loop. That's the kind of bug that only shows up in a live takeover flow.

## Session log

| Date | Work | Outcome |
|---|---|---|
| 2026-11-25 | Full v1 build: scaffold, core logic, takeover loop, security, 36 tests | ✅ all green · server boots · `pytest 36/36` |
| 2026-11-25 (2) | Docs batch: README + mermaid diagrams + eraser files + handoff JSON Schema + DESIGN.md v1 | ✅ committed · UI redesign paused for direction choice |
| 2026-11-25 (3) | UI redesign applied: "Editorial Warm" — Wispr Flow inspiration (floating call bar, event chips, serif hero) + shadcn token system | ✅ DESIGN.md updated · JS/logic untouched |
| 2026-11-25 (4) | Live-run prep: GROQ_API_KEY wired into `.env` · key smoke-tested · migrated LLM off decommissioned `llama-3.1-8b-instant` → `openai/gpt-oss-20b` (reasoning_effort=low for latency) · mic-denial UX feedback added · deterministic intent fix | ✅ `pytest 36/36` · server live on :8123 · LLM ping "OK" |
| 2026-11-27 (1) | Live-run debugging: ScriptProcessor power-of-two crash + AudioContext fallback; Urdu-script ASR confusion killed (no prompt bias, reply language judged by words not script); preroll buffer; hallucination filter; **agentic tool calling** (orders/cancel/refund/store-info mock backend, replies logged in full) | ✅ `pytest 36/36` · grounded replies verified — real order data, tool-refused-cancel → offered refund |
| 2026-11-27 (2) | Voice: sample board (12 voices, `samples/index.html`); user picks wired — Orpheus `daniel` for English + Neerja Expressive for Hindi/Hinglish; brain upgraded `gpt-oss-20b` → `gpt-oss-120b`; live-awareness tools (datetime + Google News RSS); sentence-level streaming TTS | ✅ `pytest 36/36` |
| 2026-11-29 (1) | **v2 streaming pipeline**: turn-as-cancellable-task (real barge-in during ASR/LLM — mid-"thinking" interrupts cancel the in-flight turn); streamed LLM with tool rounds chained to sentence-level TTS via ordered queue; partial ASR — live interim transcripts in UI + word-probe barge-in during agent speech; preroll on every interrupt path; probes separated via `partial` flag | ✅ `pytest 36/36` · streaming brain measured: first token 1,137ms, tool at 820ms, full 1,210ms · server v0.2.0 live |
| 2026-12-01 (1) | **Call Planner (pre-call rehearsal)** — user gives the purpose → research via Google News RSS + Wikipedia (keyless, after Bing/Google/Reddit bot-walls proved hostile; Playwright Chromium kept as a diagnostic tool) → LLM drafts goal, tone, humane principles, opening line, 9-turn Hinglish demo transcript, compliance risks → rendered in the UI → injected as the live brief for the next phone call; one-click "📞 Place a call" button in the web app; Samvad greets phone callers in its own voice | ✅ `pytest 36/36` · EMI planner verified: 4 humane principles, 9-turn transcript incl. a cash-flow moment handled with a no-penalty extension · server v0.2.0 live |
| next | **Sequence step 2: real phone call** (Twilio/Exotel media streams into the pipeline) → BFSI collections demo → Samvad Live deploy → benchmark posts | ⬜ |
