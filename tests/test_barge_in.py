from server.barge_in import BargeInJudge, classify_interrupt, estimate_remaining


def test_judge_needs_consecutive_active_frames():
    j = BargeInJudge(frames_needed=3)
    assert j.on_frame(True) is False
    assert j.on_frame(True) is False
    assert j.on_frame(True) is True


def test_judge_resets_on_inactive_frame():
    j = BargeInJudge(frames_needed=3)
    assert j.on_frame(True) is False
    assert j.on_frame(True) is False
    assert j.on_frame(False) is False  # cough / gap resets the count
    assert j.on_frame(True) is False
    assert j.on_frame(True) is False
    assert j.on_frame(True) is True


def test_classify_hard_stop():
    assert classify_interrupt("arre ruk ruk") == "hard_stop"
    assert classify_interrupt("wait wait") == "hard_stop"


def test_classify_noise():
    assert classify_interrupt("hmm ok acha") == "noise"
    assert classify_interrupt("") == "noise"
    assert classify_interrupt("...") == "noise"


def test_classify_redirect():
    assert classify_interrupt("arre ruk ruk, Delhi bhejo usko") == "redirect"
    assert classify_interrupt("no no wait, kal karna hai") == "redirect"
    assert classify_interrupt("Delhi bhejo usko") == "redirect"


def test_estimate_remaining():
    text = "x" * 100
    assert estimate_remaining(text, 0) == text  # nothing heard -> full text
    # ~2000 bytes/sec * 14 chars/sec -> 2000 bytes ~= 14 chars spoken
    assert estimate_remaining(text, 2000) == "x" * 86
    assert estimate_remaining(text, 10_000_000) == ""  # everything heard
