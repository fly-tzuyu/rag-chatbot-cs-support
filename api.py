"""FastAPI endpoints for Bookabook knowledge retrieval."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.config import get_settings
from src.retrieval import RetrievalError, search

settings = get_settings()
api_log = Path(__file__).resolve().parent / "logs" / "api.log"
api_log.parent.mkdir(parents=True, exist_ok=True)
logger = logging.getLogger("bookabook.api")
if not logger.handlers:
    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(api_log, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)

app = FastAPI(title="Bookabook RAG Retrieval API", version="1.0.0")


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    source_type: str | None = Field(default=None, max_length=100)
    top_k: int = Field(default=5, ge=1, le=20)


@app.get("/health")
def health() -> dict[str, str]:
    if not settings.database_url:
        logger.error("DATABASE_URL belum dikonfigurasi")
        return {"status": "degraded", "api": "ok", "database": "disconnected", "detail": "DATABASE_URL belum dikonfigurasi"}
    try:
        with psycopg.connect(settings.database_url, connect_timeout=5, application_name="bookabook-retrieval-health") as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status": "ok", "api": "ok", "database": "connected"}
    except Exception:
        logger.exception("Health check gagal menghubungi PostgreSQL")
        return {"status": "degraded", "api": "ok", "database": "disconnected", "detail": "Koneksi PostgreSQL gagal; periksa SSH tunnel dan DATABASE_URL"}


@app.post("/search")
def search_endpoint(payload: SearchRequest) -> dict:
    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="query tidak boleh kosong atau hanya berisi spasi")
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="DATABASE_URL belum dikonfigurasi")
    logger.info("Search diterima (query_chars=%d, source_type=%s, top_k=%d)", len(query), payload.source_type, payload.top_k)
    try:
        results = search(settings.database_url, query, payload.source_type, payload.top_k)
    except RetrievalError as exc:
        logger.error("Search gagal: %s", exc)
        status_code = 502 if "Gemini" in str(exc) else 503
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Kesalahan tak terduga pada endpoint search")
        raise HTTPException(status_code=500, detail="Terjadi kesalahan internal saat mencari knowledge base") from exc
    return {"query": query, "results": results, "count": len(results)}
