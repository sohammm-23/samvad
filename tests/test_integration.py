"""Full end-to-end integration test over real websockets with fake
ASR/LLM/TTS. Exercises the entire saga:

  talk -> barge-in during synthesis -> redirect turn -> noise-resume ->
  escalation -> handoff packet -> desk accept -> human takeover ->
  human spoken turn -> handback to AI

Timing note: TTS is delivered as ONE audio blob when synthesis completes,
so a barge-in is triggered by sending interrupt frames right after an
utterance ends — while the server is still synthesizing. No network, no
API keys: server modules are monkeypatched.
"""
import array
import asyncio

import pytest
from fastapi.testclient import TestClient

import server.main as M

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
state = {"asr": 0, "llm": 0}


async def fake_transcribe(pcm: bytes, partial: bool = False) -> str:
    if partial:
        return ""  # interim probes don't consume the scripted final turns
    text = ASR_SCRIPT[min(state["asr"], len(ASR_SCRIPT) - 1)]
    state["asr"] += 1
    return text


async def fake_complete(messages):
    llm_calls.append(messages[-1]["content"])
    reply = LLM_REPLIES[min(state["llm"], len(LLM_REPLIES) - 1)]
    state["llm"] += 1
    return reply


async def fake_stream_reply(messages):
    """v2 streaming brain fake — same event contract as llm.stream_reply."""
    llm_calls.append(messages[-1]["content"])
    reply = LLM_REPLIES[min(state["llm"], len(LLM_REPLIES) - 1)]
    state["llm"] += 1
    for i in range(0, len(reply), 8):
        yield "text", reply[i:i + 8]
        await asyncio.sleep(0.04)


async def fake_say(text: str, voice=None):
    tts_calls.append(text)
    await asyncio.sleep(0.8)  # long enough to barge in mid-"speech"
    return b"AUDIO_CHUNK", "wav"


async def fake_synth(text: str, voice=None) -> bytes:
    tts_calls.append(f"[bc]{text}")
    return b"BC_SOUND"


@pytest.fixture(autouse=True)
def _patch(monkeypatch):
    state["asr"] = state["llm"] = 0
    llm_calls.clear()
    tts_calls.clear()
    monkeypatch.setattr(M.asr, "transcribe", fake_transcribe)
    monkeypatch.setattr(M.llm, "stream_reply", fake_stream_reply)
    monkeypatch.setattr(M.tts, "say", fake_say)
    monkeypatch.setattr(M.tts, "synth", fake_synth)
    M.PENDING.clear()
    M.SESSIONS.clear()
    yield
    M.PENDING.clear()
    M.SESSIONS.clear()


def _frame(active: bool) -> bytes:
    v = 12000 if active else 0
    return array.array("h", [v] * 2048).tobytes()

F_ACTIVE, F_SILENCE = _frame(True), _frame(False)

def utterance(ws, active=10):
    for _ in range(active):
        ws.send_bytes(F_ACTIVE)
    for _ in range(8):
        ws.send_bytes(F_SILENCE)

def to_idle(ws):
    for _ in range(8):
        ws.send_bytes(F_SILENCE)

def barge_in(ws):
    """Interrupt right after an utterance: the 8th silence frame triggers
    tts_start, so three active frames land while the agent is synthesizing."""
    for _ in range(3):
        ws.send_bytes(F_ACTIVE)

def recv_until(ws, mtype, limit=300):
    for _ in range(limit):
        m = ws.receive_json()
        if m.get("type") == mtype:
            return m
    raise AssertionError(f"never received {mtype}")


def test_full_takeover_saga():
    client = TestClient(M.app)
    with client.websocket_connect("/ws?token=test-token-123") as caller:
        caller.receive_json()  # initial status

        # -- u1: normal turn completes; single audio blob arrives --
        utterance(caller)
        audio = recv_until(caller, "audio")
        assert audio["data"]
        assert llm_calls == ["Delhi wali order ka status batao"]

        # -- u2: barge-in DURING synthesis (no audio ever delivered) --
        to_idle(caller)
        utterance(caller)
        barge_in(caller)
        st = recv_until(caller, "agent_stopped")
        assert st["latency_ms"] < 300

        # -- u3: "acha acha" -> stage-2 noise: no reply, straight to idle --
        to_idle(caller)
        utterance(caller)
        to_idle(caller)
        assert "arre ruk ruk, Delhi bhejo usko" in llm_calls  # u2's stream started pre-cancel

        # -- u4: frustration -> escalation + handoff packet --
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

    assert llm_calls[0] == "Delhi wali order ka status batao"
    assert llm_calls[-1] == "theek hai dhanyawad"
    assert "mera order number A112 hai" not in llm_calls  # human turn never hit the LLM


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
