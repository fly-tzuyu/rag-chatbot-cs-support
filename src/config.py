"""Environment and project configuration."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    database_url: str
    input_root: Path
    log_file: Path
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    target_chunk_tokens: int = 500
    overlap_tokens: int = 75

def get_settings() -> Settings:
    input_root = Path(os.getenv("INPUT_ROOT", str(PROJECT_ROOT / "output"))).expanduser()
    if not input_root.is_absolute():
        input_root = (PROJECT_ROOT / input_root).resolve()
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        database_url=os.getenv("DATABASE_URL", "").strip(),
        input_root=input_root,
        log_file=PROJECT_ROOT / "logs" / "ingestion.log",
    )
