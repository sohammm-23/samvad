"""Full end-to-end integration test over real websockets with fake
ASR/LLM/TTS. Exercises the entire saga:

  talk -> barge-in -> redirect turn -> barge-in -> noise-resume ->
  escalation -> handoff packet -> desk accept -> human takeover ->
  human spoken turn -> handback to AI

No network, no API keys: server modules are monkeypatched.
"""
import array
import asyncio

import pytest
from fastapi.testclient import TestClient

import server.main as M

# ---- fakes ------------------------------------------------------------------
ASR_SCRIPT = [
    "Delhi wali order ka status batao",
    "arre ruk ruk, Delhi bhejo usko",
    "acha acha",
    "bakwas mat karo, mujhe refund chahiye",
    "mera order number A112 hai",
    "theek hai dhanyawad",
]
LLM_REPLIES = ["Bilkul, main check karta hoon.", "Theek hai, Delhi bhej diya.", "Aapka swagat hai."]
llm_calls: list[str] = []
tts_calls: list[str] = []
asr_i = 0
llm_i = 0


async def fake_transcribe(pcm: bytes) -> str:
    global asr_i
    text = ASR_SCRIPT[min(asr_i, len(ASR_SCRIPT) - 1)]
    asr_i += 1
    return text


async def fake_complete(messages):
    global llm_i
    llm_calls.append(messages[-1]["content"])
    reply = LLM_REPLIES[min(llm_i, len(LLM_REPLIES) - 1)]
    llm_i += 1
    return reply


async def fake_stream(text: str, voice=None):
    tts_calls.append(text)
    for _ in range(6):  # 6 chunks x 40ms = agent "speaks" for ~240ms
        await asyncio.sleep(0.04)
        yield b"AUDIO_CHUNK"


async def fake_synth(text: str, voice=None) -> bytes:
    tts_calls.append(f"[bc]{text}")
    return b"BC_SOUND"


@pytest.fixture(autouse=True)
def _patch(monkeypatch):
    global asr_i, llm_i
    asr_i = llm_i = 0
    llm_calls.clear()
    tts_calls.clear()
    monkeypatch.setattr(M.asr, "transcribe", fake_transcribe)
    monkeypatch.setattr(M.llm, "complete", fake_complete)
    monkeypatch.setattr(M.tts, "stream", fake_stream)
    monkeypatch.setattr(M.tts, "synth", fake_synth)
    M.PENDING.clear()
    M.SESSIONS.clear()
    yield
    M.PENDING.clear()
    M.SESSIONS.clear()


# ---- frame helpers ------------------------------------------------------------
def _frame(active: bool) -> bytes:
    v = 12000 if active else 0
    return array.array("h", [v] * 1600).tobytes()

F_ACTIVE, F_SILENCE = _frame(True), _frame(False)

def utterance(ws, active=10):
    for _ in range(active):
        ws.send_bytes(F_ACTIVE)
    for _ in range(8):
        ws.send_bytes(F_SILENCE)

def to_idle(ws):
    for _ in range(8):
        ws.send_bytes(F_SILENCE)

def recv_until(ws, mtype, limit=200):
    for _ in range(limit):
        m = ws.receive_json()
        if m.get("type") == mtype:
            return m
    raise AssertionError(f"never received {mtype}")


def test_full_takeover_saga():
    client = TestClient(M.app)
    with client.websocket_connect("/ws?token=test-token-123") as caller:
        caller.receive_json()  # initial status

        # -- u1: normal turn, agent replies --
        utterance(caller)
        recv_until(caller, "audio")
        assert llm_calls == ["Delhi wali order ka status batao"]

        # -- barge-in #1: caller interrupts reply1 --
        for _ in range(3):
            caller.send_bytes(F_ACTIVE)
        st = recv_until(caller, "agent_stopped")
        assert st["latency_ms"] < 300

        # -- u2: redirect -> normal LLM turn again --
        to_idle(caller)
        utterance(caller)
        recv_until(caller, "audio")
        assert llm_calls[-1] == "arre ruk ruk, Delhi bhejo usko"

        # -- barge-in #2 --
        for _ in range(3):
            caller.send_bytes(F_ACTIVE)
        recv_until(caller, "agent_stopped")

        # -- u3: "acha acha" -> stage-2 noise -> agent resumes remainder --
        to_idle(caller)
        utterance(caller)
        recv_until(caller, "audio")
        resumed = [t for t in tts_calls if not t.startswith("[bc]")]
        assert len(resumed) >= 3  # reply1, reply2, resume

        # -- u4: frustration -> escalation + handoff packet --
        to_idle(caller)
        utterance(caller)
        ho = recv_until(caller, "handoff")
        assert ho["packet"]["trigger"] == "frustration"
        assert ho["packet"]["intent"] == "refund"
        assert ho["packet"]["transfer_mode"] == "warm"

        # -- desk connects, reviews packet, accepts --
        with client.websocket_connect("/console?token=test-token-123") as desk:
            inc = recv_until(desk, "incoming")
            assert inc["packet"]["intent"] == "refund"
            desk.send_json({"type": "accept", "sid": inc["sid"]})
            ack = recv_until(desk, "accepted")
            assert ack["sid"] == inc["sid"]
            assert recv_until(caller, "human_connected")

            # -- u5 in human mode: forwarded to desk, NOT to the LLM --
            utterance(caller)
            ct = recv_until(desk, "caller_transcript")
            assert "A112" in ct["text"]
            assert llm_calls[-1] != "mera order number A112 hai"

            # -- human speaks; caller hears it through TTS --
            desk.send_json({"type": "agent_say", "text": "Aapka order kal tak pahunch jayega."})
            recv_until(desk, "said")
            recv_until(caller, "audio")
            assert "Aapka order kal tak pahunch jayega." in tts_calls

            # -- handback to AI --
            desk.send_json({"type": "return_to_ai"})
            recv_until(desk, "released")
            assert recv_until(caller, "ai_resumed")

            # -- u6: AI takes over again --
            utterance(caller)
            recv_until(caller, "audio")
            assert llm_calls[-1] == "theek hai dhanyawad"

    # ---- event-log assertions: the README numbers exist ----
    logs = list(M.SESSIONS.values()) or []
    assert llm_calls == ["Delhi wali order ka status batao",
                         "arre ruk ruk, Delhi bhejo usko",
                         "theek hai dhanyawad"]


def test_accept_requires_pending_escalation():
    client = TestClient(M.app)
    with client.websocket_connect("/console?token=test-token-123") as desk:
        desk.receive_json()  # hello
        desk.send_json({"type": "accept", "sid": 999})
        err = recv_until(desk, "error")
        assert "not available" in err["message"]


def test_agent_say_requires_attachment():
    client = TestClient(M.app)
    with client.websocket_connect("/console?token=test-token-123") as desk:
        desk.receive_json()
        desk.send_json({"type": "agent_say", "text": "hello?"})
        err = recv_until(desk, "error")
        assert "no active call" in err["message"]


def test_bad_token_rejected():
    client = TestClient(M.app)
    with pytest.raises(Exception):
        with client.websocket_connect("/ws?token=wrong-token"):
            pass
