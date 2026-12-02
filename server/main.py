"""Samvad server (v2) — FastAPI + two authenticated websockets (caller, desk).

v2 streaming architecture:
- The whole turn (ASR -> LLM stream -> chained TTS) runs as ONE cancellable
  task, so the frame loop keeps processing mic input during ASR, tool calls
  and synthesis — a caller can interrupt the agent mid-"thinking".
- Partial ASR every ~1s: interim transcripts to the UI while the caller
  speaks, and a word-probe during agent speech that can barge-in on WORDS
  ("arre ruk", "no wait") — not just on loudness.

Security posture (v1, unchanged):
- Two WS endpoints, per-run random token (compare_digest), no admin/config
  endpoints, static served from web/ only, frame + buffer caps, per-
  connection rate limiting, generic error payloads, no secret exposure.
"""
import asyncio
import base64
import json
import os
import re
import secrets
import time
from collections import deque

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import asr, llm, tts
from . import call_planner
from .backchannel import BackchannelEngine
from .barge_in import BargeInJudge, classify_interrupt, estimate_remaining
from .config import WEB_DIR, LOGS_DIR, settings
from .escalation import EscalationSentinel
from .events import EventLog
from .fsm import TurnFSM
from .lexicons import HANDOFF_LINE, PHONE_GREETING
from .session import RateLimiter, rms_16
from .twilio_bridge import mulaw_to_pcm16
from .vad import EnergyVAD

app = FastAPI(title="Samvad")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

_GENERATED = secrets.token_urlsafe(24)


def ws_token() -> str:
    return os.environ.get("SAMVAD_WS_TOKEN") or _GENERATED


CONSOLES: set = set()      # connected human-agent desks
SESSIONS: dict = {}        # sid -> Session
PENDING: list = []         # sids with an unaccepted escalation
LAST_PLAN: dict | None = None   # call plan waiting for the next phone call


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
    return JSONResponse({"ok": True, "name": "samvad", "version": "0.2.0"})


# ---- Twilio phone-call transport -------------------------------------------------
def _public_ws_url() -> str:
    base = settings.public_url.rstrip("/")
    if base.startswith("https://"):
        return base.replace("https://", "wss://", 1) + "/media-stream"
    if base.startswith("http://"):
        return base.replace("http://", "ws://", 1) + "/media-stream"
    return ""


@app.post("/twilio/voice")
async def twilio_voice(request: Request):
    """Voice webhook: answers the call and opens the bidirectional media
    stream into Samvad. The stream URL derives from the request's own host
    (correct on any deploy), falling back to SAMVAD_PUBLIC_URL for tunnels."""
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    ws_url = f"wss://{host}/media-stream" if host else _public_ws_url()
    if not ws_url:
        return Response(
            '<?xml version="1.0" encoding="UTF-8"?><Response><Say>Samvad is not '
            'configured for phone calls yet. Goodbye.</Say></Response>',
            media_type="text/xml")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response><Connect><Stream url=\"%s\">"
        "<Parameter name=\"token\" value=\"%s\"/>"
        "</Stream></Connect></Response>" % (ws_url, ws_token())
    )
    return Response(xml, media_type="text/xml")


@app.post("/twilio/call")
async def twilio_place_call(request: Request):
    """Place a Samvad phone call to the verified mobile. Body (optional):
    {"to": "+91..."} — defaults to TWILIO_TO from .env. Consumes the trial's
    75 free voice minutes. The call's TwiML URL derives from this request's
    own host, so it lands back on whichever instance served it."""
    import httpx
    to = (await request.json() or {}).get("to") or settings.twilio_default_to
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    if host:
        voice_url = f"https://{host}/twilio/voice"
    elif settings.public_url:
        voice_url = settings.public_url.rstrip("/") + "/twilio/voice"
    else:
        return JSONResponse({"ok": False, "error": "Twilio not configured"}, status_code=400)
    if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from):
        return JSONResponse({"ok": False, "error": "Twilio not configured"}, status_code=400)
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    async with httpx.AsyncClient(timeout=30, auth=auth) as c:
        r = await c.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Calls.json",
            data={"To": to, "From": settings.twilio_from, "Url": voice_url})
    if r.status_code < 300:
        call_sid = r.json().get("sid", "")
        print(f"[phone] call placed -> {to} ({call_sid})", flush=True)
        return JSONResponse({"ok": True, "sid": call_sid, "to": to})
    return JSONResponse({"ok": False, "error": r.text[:200]}, status_code=502)


@app.post("/plan-call")
async def plan_call(request: Request):
    """Rehearse a call: research the purpose on the web, draft a humane
    transcript, and stage the plan for the next phone call."""
    global LAST_PLAN
    body = (await request.json()) or {}
    purpose = str(body.get("purpose", "")).strip()[:400]
    if not purpose:
        return JSONResponse({"ok": False, "error": "purpose required"}, status_code=400)
    try:
        plan = await call_planner.plan_call(
            purpose,
            extra_principles=[str(x)[:200] for x in (body.get("extra_principles") or [])][:10])
        LAST_PLAN = plan
        return JSONResponse({"ok": True, "plan": plan})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)[:200]}, status_code=502)


@app.websocket("/media-stream")
async def media_stream(ws: WebSocket):
    """Twilio <-> Session bridge. Auth via the 'token' Stream Parameter in
    the start event; inbound mu-law is decoded to 16k frames for on_audio,
    agent replies are transcoded back to mu-law media events."""
    await ws.accept()
    stream_sid = None
    session: Session | None = None
    adapter: TwilioMediaAdapter | None = None
    queue: asyncio.Queue = asyncio.Queue()
    drainer: asyncio.Task | None = None
    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            event = msg.get("event")
            if event == "start":
                meta = msg.get("start", {})
                stream_sid = meta.get("streamSid", "")
                params = {p.get("parameterName") or p.get("name"):
                          p.get("parameterValue") or p.get("value")
                          for p in meta.get("parameters", []) if isinstance(p, dict)}
                token = (params.get("token") or meta.get("customParameters", {}).get("token") or "")
                if not secrets.compare_digest(token, ws_token()):
                    await ws.close(code=4401)
                    return
                session = Session(ws, int(time.time() * 1000) % 10_000_000)
                session.loop = asyncio.get_running_loop()
                SESSIONS[session.sid] = session
                adapter = TwilioMediaAdapter(ws, stream_sid)
                session.ws = adapter  # Session.send -> mu-law events
                session.call_plan = dict(LAST_PLAN) if LAST_PLAN else None
                await session.status()
                print(f"[phone] call connected (stream {stream_sid})", flush=True)
                # Samvad opens the call in its own voice — never Twilio's
                asyncio.create_task(session.speak(PHONE_GREETING, source="ai"))

                async def drain():
                    carry = b""
                    while True:
                        pcm8k = await queue.get()
                        if pcm8k is None:
                            break
                        pcm16k = pcm8k  # already upsampled below
                        data = carry + pcm16k
                        while len(data) >= 4096:
                            await session.on_audio(data[:4096])
                            data = data[4096:]
                        carry = data

                drainer = asyncio.create_task(drain())
            elif event == "media" and session is not None:
                audio = base64.b64decode(msg["media"]["payload"])
                pcm8k = mulaw_to_pcm16(audio)
                # upsample 8k -> 16k before pushing into the pipeline
                n = len(pcm8k) // 2
                up = bytearray()
                for i in range(n):
                    v = int.from_bytes(pcm8k[i * 2:i * 2 + 2], "little", signed=True)
                    up += (v & 0xFF).to_bytes(1, "little")
                    up += ((v >> 8) & 0xFF).to_bytes(1, "little")
                    up += (v & 0xFF).to_bytes(1, "little")
                    up += ((v >> 8) & 0xFF).to_bytes(1, "little")
                await queue.put(bytes(up))
            elif event == "stop":
                break
    except WebSocketDisconnect:
        pass
    finally:
        await queue.put(None)
        if drainer:
            try:
                await asyncio.wait_for(drainer, timeout=3)
            except Exception:
                drainer.cancel()
        if session:
            await session._cancel_turn()
            if session.partial_task and not session.partial_task.done():
                session.partial_task.cancel()
            if session.sid in PENDING:
                PENDING.remove(session.sid)
            SESSIONS.pop(session.sid, None)
            session.log.log("session_end")
        print("[phone] call ended", flush=True)


# ---- tuning constants ---------------------------------------------------------
MAX_CHUNK = 65536
BUFFER_CAP = 16000 * 2 * 90   # 90s of speech
END_FRAMES = 7                # ~900ms trailing silence ends an utterance (128ms frames)
BC_PAUSE_FRAMES = 4           # ~512ms mid-utterance pause -> backchannel
PARTIAL_EVERY = 8             # ~1s between interim ASR probes
WORD_PROBE_EVERY = 10         # ~1.3s between word-probes during agent speech
PROBE_TAIL_FRAMES = 12        # ~1.5s of mic used for the word probe
PARTIAL_TAIL_BYTES = 16000 * 2 * 3  # last ~3s of speech for interim transcripts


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
        self.rolling: deque = deque(maxlen=16)   # last ~2s of mic (word probe)
        self.preroll: deque = deque(maxlen=2)    # pre-speech audio (no clipped first words)
        self.spoken_frames = 0
        self.silence_frames = 0
        self.turn_task: asyncio.Task | None = None    # the whole ASR->LLM->TTS turn
        self.partial_task: asyncio.Task | None = None  # interim ASR / word probe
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
        self.bad_frames = 0
        self.frame_in_state = 0
        self.echo_guard = 0  # frames to drop after killing TTS (echo tail)
        self.call_plan: dict | None = None  # brief injected from the call planner
        self.loop: asyncio.AbstractEventLoop | None = None

    # -- transport -----------------------------------------------------------
    async def send(self, obj: dict):
        """Always delivers on the caller session's loop — safe from the desk."""
        data = json.dumps(obj, ensure_ascii=False)
        if self.loop is not None and self.loop is not asyncio.get_running_loop():
            try:
                asyncio.run_coroutine_threadsafe(
                    self.ws.send_text(data), self.loop).result(timeout=5)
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

    async def _cancel_turn(self):
        if self.turn_task:
            self.turn_task.cancel()
            try:
                await self.turn_task
            except (asyncio.CancelledError, Exception):
                pass
            self.turn_task = None

    # -- speech output ---------------------------------------------------------
    async def speak(self, text: str, source: str = "ai", is_resume: bool = False):
        """Public entry — marshals onto the caller loop when called cross-loop."""
        if self.loop is not None and self.loop is not asyncio.get_running_loop():
            await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(
                self._speak_text(text, source, is_resume), self.loop))
            return
        await self._speak_text(text, source, is_resume)

    async def _speak_text(self, text: str, source: str = "ai", is_resume: bool = False):
        if not text.strip():
            return
        self.fsm.transition("tts_start")
        await self.status()
        self.agent_text = text
        self.agent_bytes_sent = 0
        self.log.log("tts_start", is_resume=is_resume, chars=len(text), source=source)
        parts = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", text) if s.strip()] or [text]
        first_audio = True
        total = 0
        for part in parts:
            clip, fmt = await tts.say(part)
            if not clip:
                continue
            if first_audio and self.utt_end_ts is not None:
                lat = int((time.time() - self.utt_end_ts) * 1000)
                self.utt_end_ts = None
                self.log.log("turn_latency", latency_ms=lat)
            first_audio = False
            total += len(clip)
            self.agent_bytes_sent += len(clip)
            await self.send({"type": "audio",
                             "data": base64.b64encode(clip).decode(),
                             "fmt": fmt})
        if total == 0:
            raise RuntimeError("voice engine produced no audio")
        self.fsm.transition("tts_done")
        await self.status()

    # -- the v2 turn: ASR -> stream LLM -> chained TTS, all cancellable ----------
    async def run_turn(self, pcm: bytes):
        try:
            try:
                text = (await asr.transcribe(pcm)).strip()
            except Exception:
                text = ""
            self.log.log("transcript_final", text=text, chars=len(pcm) // 2)
            await self.send({"type": "transcript", "text": text, "final": True})
            if len(text) < 3:
                self.log.log("transcript_ignored", text=text, reason="too_short")
                self.fsm.reset_to_idle()
                await self.status()
                return
            # the caller's turn joins history BEFORE branching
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

            # stage 2: semantic verdict on the utterance that interrupted us
            if self.was_interrupted:
                self.was_interrupted = False
                decision = classify_interrupt(text)
                self.log.log("interrupt_classified", decision=decision, text=text)
                if decision == "noise":
                    remaining = estimate_remaining(self.agent_text, self.agent_bytes_sent)
                    if remaining:
                        await self._speak_text(remaining, is_resume=True)
                    else:
                        self.fsm.reset_to_idle()
                        await self.status()
                    return
                if decision == "hard_stop":
                    await self._speak_text("Theek hai, main sun raha hoon.")
                    return
                # "redirect" falls through to a normal turn

            # escalation sentinel -> handoff packet -> offer to the desk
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
                self.history.append({"role": "user", "content": text})
                await self._speak_text(HANDOFF_LINE)
                return

            # normal agentic streamed turn
            await self._agentic_turn()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.log.log("turn_error", error=str(e)[:200])
            self.fsm.reset_to_idle()
            await self.status()
            await self.send({"type": "error", "message": "turn failed — check server log"})

    async def _agentic_turn(self):
        q: asyncio.Queue = asyncio.Queue()

        async def speak_worker():
            while True:
                part = await q.get()
                if part is None:
                    break
                clip, fmt = await tts.say(part)
                if clip:
                    if self.utt_end_ts is not None:
                        lat = int((time.time() - self.utt_end_ts) * 1000)
                        self.utt_end_ts = None
                        self.log.log("turn_latency", latency_ms=lat)
                    self.agent_bytes_sent += len(clip)
                    await self.send({"type": "audio",
                                     "data": base64.b64encode(clip).decode(),
                                     "fmt": fmt})

        worker = asyncio.create_task(speak_worker())
        full = ""
        pending = ""
        self.fsm.transition("tts_start")
        await self.status()
        self.log.log("tts_start", is_resume=False, source="ai", streaming=True)
        msgs = self.history[-12:]
        if self.call_plan:
            brief = json.dumps(self.call_plan, ensure_ascii=False)[:1800]
            msgs = [{"role": "system",
                     "content": f"LIVE CALL BRIEF — you rehearsed this call; follow its goal, "
                                f"tone and humane principles: {brief}"}] + msgs
        try:
            async for ev in llm.stream_reply(msgs):
                if ev[0] == "text":
                    pending += ev[1]
                    full += ev[1]
                    while True:
                        m = re.search(r"(?<=[.!?।])\s", pending)
                        if not m:
                            break
                        sent, pending = pending[:m.end()].strip(), pending[m.end():]
                        if sent:
                            await q.put(sent)
                elif ev[0] == "tool":
                    self.log.log("tool_exec", tool=ev[1], result=ev[2][:200])
            if pending.strip():
                await q.put(pending.strip())
        finally:
            await q.put(None)
            try:
                await worker
            except asyncio.CancelledError:
                raise
            except Exception:
                pass

        if full:
            self.history.append({"role": "assistant", "content": full})
            self.log.log("llm_reply", chars=len(full), text=full)
            self.agent_text = full
        if self.agent_bytes_sent == 0:
            self.log.log("tts_error", error="no audio produced for turn")
            self.fsm.reset_to_idle()
            await self.status()
            await self.send({"type": "error", "message": "voice engine produced no audio"})
            return
        self.fsm.transition("tts_done")
        await self.status()

    async def stop_agent(self, reason: str = "barge_in") -> int:
        t0 = time.time()
        await self._cancel_turn()
        lat = int((time.time() - t0) * 1000)
        self.fsm.transition("barge_in")
        await self.status()
        await self.send({"type": "agent_stopped", "latency_ms": lat})
        self.log.log("barge_in", latency_ms=lat, reason=reason)
        if not self.human_mode:
            self.was_interrupted = True
        self.echo_guard = 2  # drop the killed TTS's echo tail from the next transcript
        return lat

    # -- partial ASR: interim transcripts + word-triggered barge-in -------------
    async def _spawn_partial(self, pcm: bytes, mode: str, partial: bool):
        if self.partial_task and not self.partial_task.done():
            return  # one probe at a time
        self.partial_task = asyncio.create_task(self._partial_job(pcm, mode, partial))

    async def _partial_job(self, pcm: bytes, mode: str, partial: bool):
        try:
            t = (await asr.transcribe(pcm, partial=partial)).strip()
            if not t:
                return
            if mode == "ui":
                await self.send({"type": "transcript", "text": t, "final": False})
                return
            # word probe while the agent is speaking
            low = t.lower()
            if len(low) > 3 and classify_interrupt(low) in ("hard_stop", "redirect"):
                self.log.log("word_probe_hit", text=low)
                await self.stop_agent(reason="word_trigger")
        except Exception:
            pass
        finally:
            self.partial_task = None

    # -- the frame path -----------------------------------------------------------
    async def on_audio(self, raw: bytes):
        if len(raw) > MAX_CHUNK or len(raw) % 2 != 0:
            self.bad_frames += 1
            if self.bad_frames > 50:
                await self.ws.close(code=4410)
            return
        if len(self.buf) > BUFFER_CAP:
            await self._end_utterance()
            return
        self.rolling.append(raw)
        self.preroll.append(raw)
        rms = rms_16(raw)
        active = self.vad.feed(rms)
        st = self.fsm.state

        if st == "agent_speaking":
            if self.turn_task and self.judge.on_frame(active):
                await self.stop_agent()
                return
            self.frame_in_state += 1
            if (self.frame_in_state % WORD_PROBE_EVERY == 0
                    and settings.has_llm_key and not self.partial_task):
                tail = b"".join(list(self.rolling)[-PROBE_TAIL_FRAMES:])
                await self._spawn_partial(tail, "word_probe", True)
            return

        if st == "thinking":
            if active:  # caller cut in while ASR/LLM was in flight — kill the turn
                t0 = time.time()
                await self._cancel_turn()
                lat = int((time.time() - t0) * 1000)
                self.fsm.transition("speech_onset")
                self.buf.clear()
                self.buf.extend(b"".join(self.preroll))
                self.spoken_frames = 0
                self.silence_frames = 0
                self.bc.reset_utterance()
                await self.status()
                await self.send({"type": "agent_stopped", "latency_ms": lat})
                self.log.log("barge_in", latency_ms=lat, reason="thinking_interrupt")
                if not self.human_mode:
                    self.was_interrupted = True
            return

        if st == "idle":
            if active:
                self.buf.clear()
                self.buf.extend(b"".join(self.preroll))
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
            self.frame_in_state += 1
            if (self.spoken_frames % PARTIAL_EVERY == 0 and len(self.buf) > PARTIAL_TAIL_BYTES
                    and settings.has_llm_key and not self.partial_task):
                tail = bytes(self.buf)[-PARTIAL_TAIL_BYTES:]
                await self._spawn_partial(tail, "ui", True)
        else:
            self.silence_frames += 1
            sound = self.bc.on_frame(False, self.spoken_frames)
            if sound:
                self.log.log("backchannel", sound=sound, rms=round(rms, 4))
                await self.send({"type": "backchannel", "sound": sound})
                try:
                    clip = await tts.synth(sound)
                    await self.send({"type": "audio",
                                     "data": base64.b64encode(clip).decode(),
                                     "fmt": "mp3"})
                except Exception:
                    pass
            if self.silence_frames >= END_FRAMES:
                if len(self.buf) > 0:
                    await self._end_utterance()
                else:
                    self.fsm.reset_to_idle()
                    await self.status()

    async def _end_utterance(self):
        if self.partial_task and not self.partial_task.done():
            self.partial_task.cancel()  # the final ASR is authoritative
        self.fsm.transition("speech_end")  # user_speaking -> thinking
        await self.status()
        self.utt_end_ts = time.time()
        pcm = bytes(self.buf)
        self.buf.clear()
        self.spoken_frames = 0
        self.silence_frames = 0
        self.frame_in_state = 0
        self.turn_task = asyncio.create_task(self.run_turn(pcm))


# ---- caller websocket -------------------------------------------------------------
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
        await s._cancel_turn()
        if s.partial_task and not s.partial_task.done():
            s.partial_task.cancel()
        if s.console and s.human_mode:
            try:
                await s.console.send_text(json.dumps({"type": "caller_left", "sid": sid}))
            except Exception:
                pass
        if sid in PENDING:
            PENDING.remove(sid)
        SESSIONS.pop(sid, None)
        s.log.log("session_end")


# ---- human agent desk ---------------------------------------------------------------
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
