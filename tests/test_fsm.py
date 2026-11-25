from server.fsm import TurnFSM


def test_happy_path_full_cycle():
    f = TurnFSM()
    assert f.transition("speech_onset") == "user_speaking"
    assert f.transition("speech_end") == "thinking"
    assert f.transition("tts_start") == "agent_speaking"
    assert f.transition("tts_done") == "idle"
    assert f.state == "idle"


def test_barge_in_from_agent_speaking():
    f = TurnFSM()
    f.transition("speech_onset"); f.transition("speech_end"); f.transition("tts_start")
    assert f.transition("barge_in") == "user_speaking"
    assert f.state == "user_speaking"


def test_user_cuts_in_while_thinking():
    f = TurnFSM()
    f.transition("speech_onset"); f.transition("speech_end")
    assert f.transition("speech_onset") == "user_speaking"


def test_invalid_event_is_ignored():
    f = TurnFSM()
    assert f.transition("tts_start") is None  # can't speak from idle
    assert f.state == "idle"
    f.transition("speech_onset")
    assert f.transition("barge_in") is None  # can't barge into yourself
    assert f.state == "user_speaking"


def test_reset_to_idle():
    f = TurnFSM()
    f.transition("speech_onset"); f.transition("speech_end")
    f.reset_to_idle()
    assert f.state == "idle"
