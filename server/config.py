"""Configuration. Secrets are read once and NEVER exposed: only
safe_summary() (booleans, no values) leaves this module, and there is
deliberately no endpoint anywhere that serves configuration or env."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
LOGS_DIR = ROOT / "logs"


def _load_dotenv(path: Path) -> dict:
    env = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


_FILE_ENV = _load_dotenv(ROOT / ".env")


def _get(key: str, default: str = "") -> str:
    v = os.environ.get(key)
    return v if v not in (None, "") else _FILE_ENV.get(key, default)


class Settings:
    def __init__(self):
        self.groq_api_key = _get("GROQ_API_KEY")
        self.public_url = _get("SAMVAD_PUBLIC_URL", "")
        self.twilio_account_sid = _get("TWILIO_ACCOUNT_SID", "")
        self.twilio_auth_token = _get("TWILIO_AUTH_TOKEN", "")
        self.twilio_default_to = _get("TWILIO_TO", "+919518851190")
        self.twilio_from = _get("TWILIO_FROM", "+17372212163")
        self.host = _get("SAMVAD_HOST", "127.0.0.1")
        self.port = int(_get("SAMVAD_PORT", "8000"))
        self.asr_model = _get("SAMVAD_ASR_MODEL", "whisper-large-v3")
        self.llm_model = _get("SAMVAD_LLM_MODEL", "openai/gpt-oss-120b")
        self.tts_voice = _get("SAMVAD_TTS_VOICE", "en-IN-NeerjaExpressiveNeural")
        self.tts_voice_en = _get("SAMVAD_TTS_VOICE_EN", "daniel")
        self.tts_engine = _get("SAMVAD_TTS_ENGINE", "edge")  # edge | groq
        self.sample_rate = 16000

    @property
    def has_llm_key(self) -> bool:
        return bool(self.groq_api_key)

    def safe_summary(self) -> dict:
        """Only ever expose presence flags — never secret values."""
        return {
            "groq_api_key": "set" if self.groq_api_key else "missing",
            "host": self.host,
            "port": self.port,
            "asr_model": self.asr_model,
            "llm_model": self.llm_model,
            "tts_voice": self.tts_voice,
        }

    def __repr__(self):  # defensive: repr can never leak the key
        return f"Settings({self.safe_summary()})"


settings = Settings()
