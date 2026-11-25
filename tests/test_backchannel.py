from server.backchannel import BackchannelEngine, detect_language


def feed_silence(bc, n):
    sounds = []
    for _ in range(n):
        s = bc.on_frame(False, bc._spoken)
        if s:
            sounds.append(s)
    return sounds


def test_fires_on_mid_utterance_pause():
    bc = BackchannelEngine()
    bc.reset_utterance()
    for _ in range(10):
        bc.on_frame(True, 10)  # speaking
    sounds = feed_silence(bc, 6)
    assert len(sounds) == 1  # exactly one, at the 4-frame pause


def test_never_fires_on_short_utterance():
    bc = BackchannelEngine()
    bc.reset_utterance()
    for _ in range(4):
        bc.on_frame(True, 4)  # barely started
    assert feed_silence(bc, 8) == []


def test_budget_two_per_utterance():
    bc = BackchannelEngine()
    bc.reset_utterance()
    for _ in range(12):
        bc.on_frame(True, 12)
    # two long pauses back to back (12 frames of silence)
    sounds = []
    for i in range(12):
        s = bc.on_frame(False, 12)
        if s:
            sounds.append(s)
        # re-speak between pauses: simulate by a burst of active frames
        if i in (4, 8):
            for _ in range(2):
                bc.on_frame(True, 14)
    assert len(sounds) == 2


def test_no_consecutive_repeat():
    bc = BackchannelEngine()
    bc.reset_utterance()
    out = []
    for cycle in range(6):
        for _ in range(10):
            bc.on_frame(True, 10)
        for _ in range(8):
            s = bc.on_frame(False, 10)
            if s:
                out.append(s)
            if s is None and bc._pause >= 6:
                break
        bc._used = 0  # force budget available to test the repeat rule only
    # no two consecutive sounds identical
    assert all(a != b for a, b in zip(out, out[1:]))


def test_language_detection():
    assert detect_language("order Delhi bhej do yaar, kal chahiye") == "hi"
    assert detect_language("I need a refund for my order please") == "en"
    assert detect_language("") == "en"


def test_reset_utterance_restores_budget():
    bc = BackchannelEngine()
    bc.reset_utterance()
    for _ in range(10):
        bc.on_frame(True, 10)
    feed_silence(bc, 6)
    assert bc._used == 1
    bc.reset_utterance()
    assert bc._used == 0
