"""Twilio Media Streams bridge — the phone-call transport for Samvad.

Flow: caller dials the Twilio number -> Twilio POSTs /twilio/voice ->
TwiML <Connect><Stream> opens wss://.../media-stream (bidirectional,
8kHz mu-law) -> this bridge decodes frames into the SAME Session pipeline
the browser uses (FSM, barge-in, backchannels, tools, handoff) and
encodes the agent's replies back into mu-law media events.

Auth: our per-run token travels as a Stream <Parameter> and is verified
in the "start" event before any audio is accepted.
"""
import asyncio
import base64
import json
import io
import wave

from .config import settings

# ---- G.711 mu-law codec (no audioop dependency; audioop left the stdlib) ----
_BIAS = 0x84
_CLIP = 32635


def ulaw2linear(u_val: int) -> int:
    u_val = ~u_val & 0xFF
    t = ((u_val & 0x0F) << 3) + _BIAS
    t <<= (u_val & 0x70) >> 4
    return t - _BIAS if (u_val & 0x80) == 0 else _BIAS - t


def linear2ulaw(pcm_val: int) -> int:
    sign = 0x80 if pcm_val < 0 else 0x00
    pcm_val = abs(pcm_val)
    if pcm_val > _CLIP:
        pcm_val = _CLIP
    pcm_val += _BIAS
    exponent, mask = 7, 0x4000
    while exponent > 0 and not (pcm_val & mask):
        exponent -= 1
        mask >>= 1
    mantissa = (pcm_val >> (exponent + 3)) & 0x0F
    return ~(sign | (exponent << 4) | mantissa) & 0xFF


def mulaw_to_pcm16(data: bytes) -> bytes:
    """8kHz mu-law -> 16-bit linear PCM bytes (still 8kHz)."""
    out = bytearray()
    for b in data:
        v = ulaw2linear(b)
        out += (v & 0xFF).to_bytes(1, "little")
        out += ((v >> 8) & 0xFF).to_bytes(1, "little")
    return bytes(out)


def pcm16_to_mulaw(data: bytes) -> bytes:
    n = len(data) // 2
    out = bytearray(n)
    for i in range(n):
        v = int.from_bytes(data[i * 2:i * 2 + 2], "little", signed=True)
        out[i] = linear2ulaw(v)
    return bytes(out)


def resample_linear(pcm: bytes, from_rate: int, to_rate: int) -> bytes:
    """Linear-interpolation resample on 16-bit mono samples."""
    if from_rate == to_rate or not pcm:
        return pcm
    n = len(pcm) // 2
    samples = [int.from_bytes(pcm[i * 2:i * 2 + 2], "little", signed=True) for i in range(n)]
    ratio = from_rate / to_rate
    out_n = int(n / ratio)
    out = bytearray()
    for i in range(out_n):
        pos = i * ratio
        i0 = int(pos)
        i1 = min(i0 + 1, n - 1)
        t = pos - i0
        v = int(samples[i0] * (1 - t) + samples[i1] * t)
        out += (v & 0xFF).to_bytes(1, "little")
        out += ((v >> 8) & 0xFF).to_bytes(1, "little")
    return bytes(out)


def wav_to_pcm16(wav_bytes: bytes, target_rate: int = 16000) -> bytes:
    """Strip a WAV container, return 16-bit mono PCM at target_rate."""
    w = wave.open(io.BytesIO(wav_bytes), "rb")
    rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
    raw = w.readframes(w.getnframes())
    if width == 2:
        mono = raw
        if channels == 2:  # average stereo
            mono = bytearray()
            for i in range(0, len(raw), 4):
                l = int.from_bytes(raw[i:i + 2], "little", signed=True)
                r = int.from_bytes(raw[i + 2:i + 4], "little", signed=True)
                v = (l + r) // 2
                mono += (v & 0xFF).to_bytes(1, "little")
                mono += ((v >> 8) & 0xFF).to_bytes(1, "little")
        return resample_linear(bytes(mono), rate, target_rate)
    raise ValueError(f"unsupported wav sample width {width}")


async def mp3_to_pcm16(mp3_bytes: bytes, target_rate: int = 16000) -> bytes:
    """Decode mp3 to 16-bit mono PCM via ffmpeg (available on this machine)."""
    import tempfile
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-loglevel", "error", "-i", "pipe:0",
        "-ar", str(target_rate), "-ac", "1", "-f", "s16le", "pipe:1",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL)
    out, _ = await proc.communicate(mp3_bytes)
    return out


class TwilioMediaAdapter:
    """Duck-types the browser websocket for Session: send_text(json) is the
    only surface Session uses. 'audio' payloads are transcoded to mu-law
    media events; control messages are logged to the server console."""

    def __init__(self, twilio_ws, stream_sid: str):
        self.twilio_ws = twilio_ws
        self.stream_sid = stream_sid
        self.sequence = 0

    async def send_text(self, data: str):
        try:
            msg = json.loads(data)
        except json.JSONDecodeError:
            return
        if msg.get("type") != "audio":
            kind = msg.get("type")
            extra = ""
            if kind == "transcript":
                extra = f" | {msg.get('text', '')[:60]}"
            elif kind == "handoff":
                extra = f" | {msg.get('packet', {}).get('trigger', '')}"
            print(f"[phone] {kind}{extra}", flush=True)
            return
        try:
            audio = base64.b64decode(msg["data"])
            if msg.get("fmt") == "wav":
                pcm = wav_to_pcm16(audio)          # 16k mono linear
            elif msg.get("fmt") == "mp3":
                pcm = await mp3_to_pcm16(audio)    # decode via ffmpeg
            else:
                pcm = audio
            pcm8k = resample_linear(pcm, 16000, 8000)
            payload = base64.b64encode(pcm16_to_mulaw(pcm8k)).decode()
            self.sequence += 1
            await self.twilio_ws.send_text(json.dumps({
                "event": "media",
                "streamSid": self.stream_sid,
                "media": {"payload": payload},
                "sequenceNumber": str(self.sequence),
            }))
        except Exception as e:
            print(f"[phone] audio xmit failed: {str(e)[:120]}", flush=True)

    async def drain_session_frames(self, session, queue: asyncio.Queue):
        """Split decoded 16k audio into 2048-sample frames for Session.on_audio."""
        carry = b""
        while True:
            pcm8k = await queue.get()
            if pcm8k is None:
                break
            pcm16k = resample_linear(pcm8k, 8000, 16000)
            data = carry + pcm16k
            while len(data) >= 4096:  # 2048 samples * 2 bytes
                await session.on_audio(data[:4096])
                data = data[4096:]
            carry = data
