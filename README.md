# Samvad — conversation dynamics for voice AI agents

**Turn-taking, barge-in, backchanneling, and human handoff as first-class, measurable components of a voice agent.**

Most voice agents today are a cascade — ears (ASR) → brain (LLM) → mouth (TTS) — glued over a phone network. The glue makes calls *possible*; what makes them *feel human* is the layer nobody builds: knowing when to stop talking, when to acknowledge, and when to fetch a human. Samvad is that layer, instrumented end-to-end.

```
tests: 36 passing · stack: Python 3.12 · FastAPI · Groq (whisper-large-v3-turbo, llama-3.1-8b) · edge-tts
```

## The problem, in one number

A caller tolerates ~800ms of silence before an AI sounds robotic — and starts
talking over it above ~250ms. Every product decision below is a war against
milliseconds and social awkwardness:

| Behavior | Why cascade agents fail at it |
|---|---|
| **Barge-in** | TTS streams can't be killed *intelligently* — a cough cuts the agent off, or a real interruption is ignored |
| **Backchannel** | Agents sit dumbly silent while you ramble — no "acha…", no "go on" |
| **Handoff** | 18% of support calls escalate to humans (Bolna's published number) — and the human starts with zero context |
| **Hinglish** | Callers code-mix mid-sentence; demos are recorded in clean English |

## Architecture

```mermaid
flowchart LR
    subgraph Client["Browser — one tab"]
        MIC["Microphone 16k mono"]
        SPK["Playback queue"]
        DESK["Agent desk popup"]
    end
    subgraph Core["Samvad server (FastAPI)"]
        WS["caller socket /ws"]
        VAD["EnergyVAD (hysteresis + noise floor)"]
        FSM{{"Turn-Taking FSM"}}
        BI["Barge-in: stage-1 acoustic + stage-2 semantic"]
        BC["BackchannelEngine"]
        SENT["EscalationSentinel"]
        LOOP["Session loop"]
    end
    subgraph Models["Model providers"]
        ASR["Groq whisper-large-v3-turbo"]
        LLM["Groq llama-3.1-8b-instant"]
        TTS["edge-tts streaming"]
    end
    LOG[("JSONL event log")]
    MET["scripts/report.py"]

    MIC -->|PCM frames| WS --> VAD --> FSM
    FSM --> BI --> LOOP
    FSM --> BC --> LOOP
    FSM --> SENT --> LOOP
    LOOP --> ASR & LLM & TTS
    DESK <-->|"accept · agent_say · return_to_ai"| LOOP
    LOOP --> SPK
    LOOP --> LOG --> MET
```

Every hop writes a timestamped event to JSONL — the metrics in this README are
computed from real sessions, not asserted.

### The turn-taking FSM

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> user_speaking: speech_onset
    user_speaking --> thinking: speech_end (700ms silence)
    thinking --> agent_speaking: tts_start
    thinking --> user_speaking: speech_onset (user cuts in)
    agent_speaking --> user_speaking: barge_in (3 active frames)
    agent_speaking --> idle: tts_done
    user_speaking --> idle: reset (nothing said)
```

## The three components

### 1 · Two-stage barge-in
**Stopping is acoustic; deciding is semantic.**

- **Stage 1 (~300ms):** 3 consecutive active mic frames while the agent speaks → TTS killed mid-word. Stop latency is measured and logged on every occurrence.
- **Stage 2 (post-stop):** the interrupted utterance is transcribed and classified (Hinglish-aware keyword sets):
  - `hard_stop` — "arre ruk ruk" → agent goes quiet, listens
  - `noise` — "hmm, acha acha" → agent **resumes exactly where it was cut off** (byte-fraction estimate of what the caller actually heard)
  - `redirect` — "ruk ruk, Delhi bhejo usko" → responds to the new instruction

### 2 · Backchannel engine
While the caller speaks, the agent emits "acha / haan / theek hai / go on" —
but only at mid-utterance pauses (400ms), max 2 per utterance, never the same
sound twice in a row, never over the caller's words. Language detection from
Latin-script Hindi markers picks the Hinglish or English sound bank per turn.

### 3 · Escalation → human takeover loop
The sentinel watches every turn (priority: **explicit ask > frustration > low
confidence**; frustration lexicon includes the real phrases — *bakwas mat
karo*, *pagal ho gaye ho*, *sunai nahi de raha*). On fire it broadcasts a
**Handoff Packet** and a human agent console (in-page popup) takes over:

```mermaid
sequenceDiagram
    participant C as Caller
    participant A as Samvad AI
    participant D as Agent desk
    C->>A: "bakwas mat karo, mujhe refund chahiye"
    A->>A: Sentinel fires (frustration)
    A-->>D: HandoffPacket (broadcast)
    A-->>C: "Main aapko human agent se connect kar raha hoon…"
    D->>A: accept(sid)
    Note over A: human_mode = true — AI paused
    C->>A: "mera order number A112 hai"
    A-->>D: caller transcript (live)
    D->>A: agent_say(text)
    A-->>C: spoken via TTS, tagged [human agent] in history
    D->>A: return_to_ai
    Note over A: AI resumes with full context
```

The packet is a structured, adoptable artifact — JSON Schema in
[`docs/handoff-packet.schema.json`](docs/handoff-packet.schema.json):

```json
{
  "trigger": "frustration",
  "confidence": 0.30,
  "intent": "refund",
  "transcript": [{"role": "user", "content": "bakwas mat karo, mujhe refund chahiye"}],
  "emotion_timeline": [],
  "summary": "Caller is discussing: refund. Recent: bakwas mat karo, mujhe refund chahiye",
  "transfer_mode": "warm"
}
```

Design rationale: `transcript` so the human never replays the call ·
`intent` so triage is instant · `summary` because humans skim ·
`transfer_mode: warm` because dropping a frustrated caller into a cold queue
is how churn is manufactured.

## Metrics (from real session logs)

> ⏳ *Pending first live-audio sessions — run `python -m scripts.report logs/<session>.jsonl` after a call and these cells fill themselves.*

| Metric | Meaning | p50 | p95 |
|---|---|---|---|
| Barge-in stop latency (ms) | speech onset → TTS killed | — | — |
| Barge-in false-stop rate | coughs/creaks that cut the agent | — | — |
| Backchannel placement | fired on clause pauses, not mid-word | — | — |
| Over-talk rate | backchannel overlapping caller speech | — | — |
| Turn latency (ms) | caller stopped → agent's first word | — | — |
| Handoff trigger precision | escalations that were real | — | — |
| Takeover wait (ms) | escalation → human accepted | — | — |

## Hinglish

Hinglish is not a feature flag — it's the default test bed:

- ASR on `whisper-large-v3-turbo` (materially better on code-mixed speech than smaller models)
- LLM system prompt mirrors the caller's language (Hinglish in → Hinglish out)
- Backchannel banks, hard-stop words, noise words, frustration phrases, and
  intent keywords all have Hinglish sets (`server/lexicons.py`)
- Barge-in judgments tuned on code-mixed interruptions: *"arre ruk ruk, Delhi bhejo usko"* must classify as **redirect**, not hard-stop

## Security posture

- Single random per-run websocket token (`secrets.token_urlsafe`), `compare_digest`-checked; desk and caller sockets both guarded
- API keys live server-side; the client-facing summary exposes **presence flags only** — and a test enforces that no admin/env/config route can ever exist
- Frame-size caps (64KB), utterance buffer cap (90s), per-connection rate limiting (300 msg/2s), malformed-JSON kill counter
- Server binds `127.0.0.1` by default; error payloads to clients are generic
- v1 is a local demo over HTTP/WS — production needs TLS and persistent identity (documented, not hidden)

## Run it

```bash
cp .env.example .env            # add GROQ_API_KEY
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn server.main:app
# open the printed URL (token included), press Start, then:
#   · interrupt the agent mid-sentence        → barge-in + stage-2 recovery
#   · say "arre ruk ruk, Delhi bhejo usko"    → redirect turn
#   · ramble a long sentence                  → backchannels
#   · say "bakwas mat karo, refund chahiye"   → escalation → Agent desk popup
```

Tests:

```bash
.venv/bin/pytest tests/ -q     # 36 passing, incl. the full takeover saga
```

## Repo map

```
server/
  main.py          FastAPI app, session loop, takeover loop, auth
  fsm.py           turn-taking state machine
  barge_in.py      stage-1 judge + stage-2 classifier + resume estimator
  backchannel.py   sound banks, pause detection, budgets
  escalation.py    sentinel + handoff packet
  asr.py llm.py tts.py vad.py        provider wrappers (all swappable)
  lexicons.py      Hinglish/English keyword sets + sound banks
  events.py metrics.py session.py   JSONL logging, aggregation, rate limiting
web/index.html     caller UI + agent desk popup (docs/DESIGN.md)
tests/             7 suites, 36 tests
scripts/report.py  README numbers from a session log
docs/              DESIGN.md · diagrams/ · handoff-packet.schema.json
```

## Backlog (deliberately out of v1)

Silero VAD · prosody-based clause detection · LLM fallback for ambiguous interrupt classification · 30-scenario eval corpus · LLM-written handoff summaries · live metrics dashboard (Next.js) · telephony transport (Exotel/Twilio media streams) · multi-caller desk queue
