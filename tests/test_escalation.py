from server.escalation import EscalationSentinel, detect_intent, _mk_summary


def test_explicit_ask_has_top_priority():
    s = EscalationSentinel()
    assert s.check("please connect me to a human") == "explicit_ask"
    assert s.check("bakwas mat karo, human agent se baat karo") == "explicit_ask"


def test_frustration_triggers():
    s = EscalationSentinel()
    assert s.check("bakwas mat karo, mujhe refund chahiye") == "frustration"
    assert s.check("you are useless, sunai nahi de raha") == "frustration"


def test_no_trigger_on_calm_text():
    s = EscalationSentinel()
    assert s.check("Delhi wali order ka status batao") is None
    assert s.check("") is None


def test_low_confidence_trigger():
    s = EscalationSentinel()
    assert s.check("kuch bhi", llm_confidence=0.2) == "low_confidence"
    assert s.check("kuch bhi", llm_confidence=0.9) is None


def test_packet_structure():
    s = EscalationSentinel()
    history = [
        {"role": "user", "content": "Delhi wali order ka status batao"},
        {"role": "assistant", "content": "Order Delhi pahuncha diya hai"},
        {"role": "user", "content": "bakwas mat karo, refund chahiye"},
    ]
    p = s.build_packet("frustration", history)
    assert p["trigger"] == "frustration"
    assert p["intent"] == "refund"
    assert p["transfer_mode"] == "warm"
    assert len(p["transcript"]) == 3
    assert "refund" in p["summary"].lower()
    assert set(p) == {"trigger", "confidence", "intent", "transcript",
                      "emotion_timeline", "summary", "transfer_mode"}


def test_intent_detection():
    assert detect_intent("mujhe refund chahiye") == "refund"
    assert detect_intent("order cancel karo") == "cancel"
    assert detect_intent("hello hi") == "general"


def test_summary_handles_empty_transcript():
    assert "no user speech" in _mk_summary([], "general")
