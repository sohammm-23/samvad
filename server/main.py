"""Samvad server — FastAPI + two authenticated websockets (caller, console).

Security posture (v1):
- Two WS endpoints, guarded by a per-run random token (compare_digest).
- No admin endpoints. No config/env endpoint. Static files served from
  web/ only; .env lives at the repo root outside web/.
- Frame size caps, utterance buffer cap, per-connection rate limiting.
- Error payloads are generic; no internals, no secrets.
- The takeover loop is validated server-side: only escalated sessions can
  be accepted, only an attached console can speak for the human.
"""
import asyncio
import base64
import json
import os
import re
import secrets
import time
from collections import deque

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import asr, llm, tts
from .backchannel import BackchannelEngine
from .barge_in import BargeInJudge, classify_interrupt, estimate_remaining
from .config import WEB_DIR, LOGS_DIR, settings
from .escalation import EscalationSentinel
from .events import EventLog
from .fsm import TurnFSM
from .lexicons import HANDOFF_LINE
from .session import RateLimiter, rms_16
from .vad import EnergyVAD

app = FastAPI(title="Samvad")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

_GENERATED = secrets.token_urlsafe(24)


def ws_token() -> str:
    return os.environ.get("SAMVAD_WS_TOKEN") or _GENERATED


CONSOLES: set = set()      # connected human-agent consoles
SESSIONS: dict = {}        # sid -> Session
PENDING: list = []         # sids with an unaccepted escalation


@app.on_event("startup")
async def _banner():
    print(f"\n[Samvad] UI    -> http://{settings.host}:{settings.port}/?token={ws_token()}")
    print(f"[Samvad] desk  -> in-page popup: 'Agent desk' button on the same page")
    print(f"[Samvad] keys  -> {settings.safe_summary()}\n")


@app.get("/")
async def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/healthz")
async def healthz():
    return JSONResponse({"ok": True, "name": "samvad", "version": "0.1.0"})


# ---- session ----------------------------------------------------------------
MAX_CHUNK = 65536
BUFFER_CAP = 16000 * 2 * 90
END_FRAMES = 7      # ~700ms trailing silence ends an utterance


class Session:
    def __init__(self, ws: WebSocket, sid: int):
        self.ws = ws
        self.sid = sid
        self.fsm = TurnFSM()
        self.vad = EnergyVAD()
        self.judge = BargeInJudge()
        self.bc = BackchannelEngine()
        self.sentinel = EscalationSentinel()
        self.log = EventLog(LOGS_DIR / f"session_{sid}.jsonl")
        self.buf = bytearray()
        self.spoken_frames = 0
        self.silence_frames = 0
        self.agent_task: asyncio.Task | None = None
        self.agent_text = ""
        self.agent_bytes_sent = 0
        self.was_interrupted = False
        self.human_mode = False
        self.handoff_ts: float | None = None
        self.pending_packet: dict | None = None
        self.console: WebSocket | None = None
        self.history: list = []
        self.limit = RateLimiter()
        self.utt_end_ts: float | None = None
        self.utt_end_ts: float | None = None
        self.bad_frames = 0
        self.echo_guard = 0  # frames to drop after killing TTS (echo tail)
        self.preroll: deque = deque(maxlen=2)  # last frames, prepended at onset
        self.loop: asyncio.AbstractEventLoop | None = None  # caller session's loop

    async def send(self, obj: dict):
        """Always delivers on the caller session's loop — safe when invoked
        from the console's loop (human takeover)."""
        data = json.dumps(obj, ensure_ascii=False)
        if self.loop is not None and self.loop is not asyncio.get_running_loop():
            try:
                asyncio.run_coroutine_threadsafe(self.ws.send_text(data), self.loop).result(timeout=5)
            except Exception:
                pass
            return
        try:
            await self.ws.send_text(data)
        except Exception:
            pass

    def pending_packet_public(self) -> dict:
        return self.pending_packet or {}

    async def status(self, extra: dict | None = None):
        m = {"type": "status", "state": self.fsm.state, "human_mode": self.human_mode}
        if extra:
            m.update(extra)
        await self.send(m)

    async def _cancel_agent(self):
        if self.agent_task:
            self.agent_task.cancel()
            try:
                await self.agent_task
            except asyncio.CancelledError:
                pass
            self.agent_task = None

    async def speak(self, text: str, source: str = "ai", is_resume: bool = False):
        """Public entry — always executes on the caller session's loop."""
        if self.loop is not None and self.loop is not asyncio.get_running_loop():
            await asyncio.wrap_future(
                asyncio.run_coroutine_threadsafe(
                    self._speak_on_loop(text, source, is_resume), self.loop))
            return
        await self._speak_on_loop(text, source, is_resume)

    async def _speak_on_loop(self, text: str, source: str = "ai", is_resume: bool = False):
        if not text.strip():
            return
        await self._cancel_agent()
        self.fsm.transition("tts_start")
        await self.status()
        self.agent_text = text
        self.agent_bytes_sent = 0
        lat = None
        if self.utt_end_ts is not None and source == "ai" and not is_resume:
            lat = int((time.time() - self.utt_end_ts) * 1000)
            self.utt_end_ts = None
            self.log.log("turn_latency", latency_ms=lat)
        self.log.log("tts_start", is_resume=is_resume, chars=len(text), source=source)

        async def _run():
            try:
                # sentence-level streaming: speak the first sentence while the
                # rest synthesizes — no dead air, no mid-chunk stutter
                parts = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", text) if s.strip()]
                if not parts:
                    parts = [text]
                total = 0
                for part in parts:
                    clip, fmt = await tts.say(part)
                    if not clip:
                        continue
                    total += len(clip)
                    await self.send({"type": "audio",
                                     "data": base64.b64encode(clip).decode(),
                                     "fmt": fmt})
                if total:
                    self.agent_bytes_sent = total
                else:
                    raise RuntimeError("voice engine produced no audio")
                self.fsm.transition("tts_done")
                await self.status()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                # a dead voice engine must never fail silently
                self.log.log("tts_error", error=str(e)[:200])
                self.fsm.reset_to_idle()
                await self.status()
                await self.send({"type": "error", "message": "voice engine failed — check server log"})

        self.agent_task = asyncio.create_task(_run())

    async def stop_agent(self, reason: str = "barge_in") -> int:
        t0 = time.time()
        await self._cancel_agent()
        lat = int((time.time() - t0) * 1000)
        self.fsm.transition("barge_in")
        await self.status()
        await self.send({"type": "agent_stopped", "latency_ms": lat})
        self.log.log("barge_in", latency_ms=lat, reason=reason)
        if not self.human_mode:
            self.was_interrupted = True
        self.echo_guard = 2  # drop the killed TTS's echo tail from the next transcript
        return lat

    async def handle_utterance(self):
        pcm = bytes(self.buf)
        self.buf.clear()
        self.fsm.transition("speech_end")
        await self.status()
        self.utt_end_ts = time.time()

        try:
            text = await asr.transcribe(pcm)
        except Exception:
            text = ""
        self.log.log("transcript_final", text=text, chars=len(pcm) // 2)
        await self.send({"type": "transcript", "text": text, "final": True})
        if not text or len(text.strip()) < 3:
            # silence or a Whisper hallucination fragment ("Wee.") — ignore
            self.log.log("transcript_ignored", text=text, reason="too_short")
            self.fsm.reset_to_idle()
            await self.status()
            return
        # the caller's turn joins history BEFORE any branching, so the
        # handoff packet and the LLM both see the utterance that triggered them
        self.history.append({"role": "user", "content": text})

        # HUMAN MODE: forward to the desk, don't think, don't escalate
        if self.human_mode:
            if self.console:
                try:
                    await self.console.send_text(json.dumps(
                        {"type": "caller_transcript", "sid": self.sid, "text": text}))
                except Exception:
                    pass
            self.fsm.reset_to_idle()
            await self.status()
            return

        # Stage 2: semantic verdict on the utterance that interrupted us
        if self.was_interrupted:
            self.was_interrupted = False
            decision = classify_interrupt(text)
            self.log.log("interrupt_classified", decision=decision, text=text)
            if decision == "noise":
                remaining = estimate_remaining(self.agent_text, self.agent_bytes_sent)
                if remaining:
                    await self.speak(remaining, is_resume=True)
                else:
                    self.fsm.reset_to_idle()
                    await self.status()
                return
            if decision == "hard_stop":
                await self.speak("Theek hai, main sun raha hoon.")
                return
            # "redirect" falls through to a normal turn

        # Escalation sentinel -> handoff packet -> offer to the desk
        trigger = self.sentinel.check(text)
        if trigger:
            packet = self.sentinel.build_packet(trigger, self.history)
            self.pending_packet = packet
            self.handoff_ts = time.time()
            PENDING.append(self.sid)
            self.log.log("handoff", trigger=trigger, intent=packet["intent"])
            await self.send({"type": "handoff", "packet": packet})
            for c in list(CONSOLES):
                try:
                    await c.send_text(json.dumps(
                        {"type": "incoming", "sid": self.sid, "packet": packet}))
                except Exception:
                    pass
            await self.speak(HANDOFF_LINE)
            return

        # Normal LLM turn
        try:
            reply = await llm.complete(self.history[-12:])
        except Exception:
            reply = ""
        if not reply:
            self.fsm.reset_to_idle()
            await self.status()
            await self.send({"type": "error", "message": "could not generate a reply"})
            return
        self.history.append({"role": "assistant", "content": reply})
        self.log.log("llm_reply", chars=len(reply), text=reply)
        await self.speak(reply)

    async def on_audio(self, raw: bytes):
        if len(raw) > MAX_CHUNK or len(raw) % 2 != 0:
            self.bad_frames += 1
            if self.bad_frames > 50:
                await self.ws.close(code=4410)
            return
        if len(self.buf) > BUFFER_CAP:  # run-away buffer guard
            await self.handle_utterance()
            return
        self.preroll.append(raw)  # rolling pre-speech audio (stops first-word clipping)
        rms = rms_16(raw)
        active = self.vad.feed(rms)
        st = self.fsm.state

        if st == "agent_speaking":
            if self.agent_task and self.judge.on_frame(active):
                await self.stop_agent()
            return

        if st == "thinking":
            if active:
                self.fsm.transition("speech_onset")
                self.buf.clear()
                self.buf.extend(b"".join(self.preroll))
                self.spoken_frames = 0
                self.silence_frames = 0
                self.bc.reset_utterance()
                await self.status()
            return

        if st == "idle":
            if active:
                self.buf.clear()
                self.buf.extend(b"".join(self.preroll))  # pre-speech audio
                self.spoken_frames = 0
                self.silence_frames = 0
                self.bc.reset_utterance()
                self.fsm.transition("speech_onset")
                self.log.log("speech_onset")
                await self.status()
            return

        # user_speaking
        if active:
            if self.echo_guard > 0:  # speaker echo of the just-killed TTS
                self.echo_guard -= 1
                self.silence_frames = 0
                return
            self.silence_frames = 0
            self.buf.extend(raw)
            self.spoken_frames += 1
        else:
            self.silence_frames += 1
            sound = self.bc.on_frame(False, self.spoken_frames)
            if sound:
                self.log.log("backchannel", sound=sound, rms=round(rms, 4))
                await self.send({"type": "backchannel", "sound": sound})
                try:
                    clip = await tts.synth(sound)
                    await self.send({"type": "audio", "data": base64.b64encode(clip).decode()})
                except Exception:
                    pass
            if self.silence_frames >= END_FRAMES:
                if len(self.buf) > 0:
                    await self.handle_utterance()
                else:
                    self.fsm.reset_to_idle()
                    await self.status()


# ---- caller websocket ----------------------------------------------------------
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    token = ws.query_params.get("token", "")
    if not secrets.compare_digest(token, ws_token()):
        await ws.close(code=4401)
        return
    await ws.accept()
    sid = int(time.time() * 1000) % 10_000_000
    s = Session(ws, sid)
    s.loop = asyncio.get_running_loop()
    SESSIONS[sid] = s
    await s.status()
    bad_json = 0
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if not s.limit.allow():
                await ws.close(code=4429)
                break
            if msg.get("bytes"):
                await s.on_audio(msg["bytes"])
            elif msg.get("text"):
                try:
                    data = json.loads(msg["text"])
                except json.JSONDecodeError:
                    bad_json += 1
                    if bad_json > 10:
                        await ws.close(code=4410)
                        break
                    continue
                if data.get("type") == "stop_agent" and s.fsm.state == "agent_speaking":
                    await s.stop_agent(reason="manual")
    except WebSocketDisconnect:
        pass
    finally:
        await s._cancel_agent()
        if s.console and s.human_mode:  # caller hung up mid-human-call
            try:
                await s.console.send_text(json.dumps({"type": "caller_left", "sid": sid}))
            except Exception:
                pass
        if sid in PENDING:
            PENDING.remove(sid)
        SESSIONS.pop(sid, None)
        s.log.log("session_end")


# ---- human agent console ---------------------------------------------------------
@app.websocket("/console")
async def console_endpoint(ws: WebSocket):
    token = ws.query_params.get("token", "")
    if not secrets.compare_digest(token, ws_token()):
        await ws.close(code=4401)
        return
    await ws.accept()
    CONSOLES.add(ws)
    limiter = RateLimiter()
    attached: Session | None = None
    try:
        await ws.send_text(json.dumps({"type": "hello"}))
        for sid in list(PENDING):
            s = SESSIONS.get(sid)
            if s and s.pending_packet:
                await ws.send_text(json.dumps(
                    {"type": "incoming", "sid": sid, "packet": s.pending_packet}))
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if not limiter.allow():
                await ws.close(code=4429)
                break
            try:
                data = json.loads(msg.get("text") or "{}")
            except json.JSONDecodeError:
                continue
            t = data.get("type")

            if t == "accept":
                sid = data.get("sid")
                s = SESSIONS.get(sid)
                if not s or sid not in PENDING or s.human_mode:
                    await ws.send_text(json.dumps({"type": "error", "message": "call not available"}))
                    continue
                PENDING.remove(sid)
                s.human_mode = True
                s.console = ws
                attached = s
                wait_ms = int((time.time() - (s.handoff_ts or time.time())) * 1000)
                s.log.log("handoff_accepted", wait_ms=wait_ms)
                await ws.send_text(json.dumps({"type": "accepted", "sid": sid, "wait_ms": wait_ms}))
                await s.send({"type": "human_connected"})
                await s.status({"human_mode": True})

            elif t == "agent_say":
                text = str(data.get("text", ""))[:500].strip()
                if not attached or not attached.human_mode or attached.console is not ws:
                    await ws.send_text(json.dumps({"type": "error", "message": "no active call attached"}))
                    continue
                if not text:
                    continue
                attached.history.append({"role": "assistant", "content": f"[human agent] {text}"})
                attached.log.log("human_turn", chars=len(text))
                await ws.send_text(json.dumps({"type": "said"}))
                await attached.send({"type": "agent_said", "text": text})
                await attached.speak(text, source="human")

            elif t == "return_to_ai":
                if attached and attached.human_mode and attached.console is ws:
                    attached.human_mode = False
                    attached.console = None
                    attached.log.log("handback")
                    await ws.send_text(json.dumps({"type": "released"}))
                    await attached.send({"type": "ai_resumed"})
                    await attached.status({"human_mode": False})
                    attached = None
    except WebSocketDisconnect:
        pass
    finally:
        CONSOLES.discard(ws)
        if attached and attached.human_mode and attached.console is ws:
            attached.human_mode = False
            attached.console = None
            try:
                await attached.send({"type": "human_left"})
                await attached.status({"human_mode": False})
            except Exception:
                pass

