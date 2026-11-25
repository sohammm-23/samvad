import os
import sys
from pathlib import Path

# make `import server.x` work without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# deterministic token for websocket security/integration tests
os.environ.setdefault("SAMVAD_WS_TOKEN", "test-token-123")
os.environ.setdefault("GROQ_API_KEY", "test-key-not-real")  # so Settings doesn't warn; never used by tests
