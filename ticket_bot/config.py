import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def load_env():
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Config:
    telegram_token: str
    ai_url: str
    ai_model: str
    database: Path

    @classmethod
    def load(cls):
        load_env()
        return cls(
            os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
            os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip(),
            ROOT / os.getenv("DATABASE_PATH", "data/tickets.sqlite3"),
        )
