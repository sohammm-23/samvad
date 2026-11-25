"""Turn-taking finite state machine — the heart of conversation dynamics.

States: idle -> user_speaking -> thinking -> agent_speaking -> idle
Interruptions: agent_speaking --barge_in--> user_speaking
               thinking       --speech_onset--> user_speaking (user cuts in
               while the model is still deciding what to say)
"""

STATES = ("idle", "user_speaking", "thinking", "agent_speaking")

TRANSITIONS = {
    "idle": {"speech_onset": "user_speaking"},
    "user_speaking": {"speech_end": "thinking", "reset": "idle"},
    "thinking": {"speech_onset": "user_speaking", "tts_start": "agent_speaking", "reset": "idle"},
    "agent_speaking": {"tts_done": "idle", "barge_in": "user_speaking", "reset": "idle"},
}


class TurnFSM:
    def __init__(self):
        self.state = "idle"

    def transition(self, event: str):
        """Apply event; return the new state or None if the event is not
        valid for the current state (state is left unchanged)."""
        nxt = TRANSITIONS.get(self.state, {}).get(event)
        if nxt is not None:
            self.state = nxt
        return nxt

    def reset_to_idle(self):
        self.state = "idle"
