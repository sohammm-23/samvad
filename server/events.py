"""Append-only JSONL event log — the source of every metric in the README."""
import json
import time
from pathlib import Path


class EventLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, type_: str, **fields) -> dict:
        rec = {"ts": round(time.time(), 4), "type": type_}
        for k, v in fields.items():
            if isinstance(v, (str, int, float, bool)) or v is None:
                rec[k] = v
            else:  # never crash the audio loop on a bad field
                rec[k] = str(v)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def read_all(self) -> list:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out
