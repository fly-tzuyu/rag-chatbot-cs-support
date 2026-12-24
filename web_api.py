"""Separate, same-origin web proxy for the Hermes Agent chat API."""
from __future__ import annotations

import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DEFAULT_HERMES_URL = "http://127.0.0.1:8642/v1/chat/completions"
HERMES_TIMEOUT = httpx.Timeout(180.0, connect=10.0)

log_dir = ROOT / "logs"
log_dir.mkdir(parents=True, exist_ok=True)
logger = logging.getLogger("bookabook.web")
if not logger.handlers:
    logger.setLevel(logging.INFO)
    file_handler = RotatingFileHandler(
        log_dir / "web_api.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(file_handler)

app = FastAPI(title="Bookabook AI Support Web", version="1.0.0")


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)


def hermes_chat_url() -> str:
    return os.getenv("HERMES_API_URL", DEFAULT_HERMES_URL).strip() or DEFAULT_HERMES_URL


def hermes_models_url(chat_url: str) -> str:
    parsed = urlsplit(chat_url)
    path = parsed.path.rstrip("/")
    suffix = "/chat/completions"
    if path.endswith(suffix):
        path = path[:-len(suffix)] + "/models"
    else:
        path = path.rstrip("/") + "/models"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def auth_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


@app.get("/api/health")
async def health() -> dict[str, str]:
    api_key = os.getenv("HERMES_API_KEY", "").strip()
    if not api_key:
        return {"status": "degraded", "hermes": "not_configured", "detail": "HERMES_API_KEY belum dikonfigurasi di .env."}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=3.0)) as client:
            response = await client.get(hermes_models_url(hermes_chat_url()), headers=auth_headers(api_key))
        if response.is_success:
            return {"status": "ok", "hermes": "connected"}
        logger.warning("Hermes health check returned HTTP %d", response.status_code)
        return {"status": "degraded", "hermes": "unavailable", "detail": f"Hermes mengembalikan HTTP {response.status_code}."}
    except httpx.HTTPError as exc:
        logger.warning("Hermes health check gagal (%s)", type(exc).__name__)
        return {"status": "degraded", "hermes": "unavailable", "detail": "Hermes tidak dapat dijangkau; periksa gateway dan URL."}


async def stream_hermes(response: httpx.Response, client: httpx.AsyncClient):
    """Forward Hermes SSE data without exposing request headers or secrets."""
    try:
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                yield line + "\n\n"
            elif not line:
                continue
        logger.info("Hermes stream selesai")
    except httpx.HTTPError as exc:
        logger.warning("Hermes stream terputus (%s)", type(exc).__name__)
        payload = json.dumps({"error": "Koneksi ke Hermes terputus saat streaming."}, ensure_ascii=False)
        yield f"data: {payload}\n\n"
    finally:
        await response.aclose()
        await client.aclose()


@app.post("/api/chat")
async def chat(payload: ChatRequest):
    api_key = os.getenv("HERMES_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503, detail="HERMES_API_KEY belum dikonfigurasi di file .env.")
    if payload.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="Pesan terakhir harus berasal dari user.")

    messages = [{"role": "system"}]
    messages.extend(message.model_dump() for message in payload.messages)
    request_body = {"model": "hermes-agent", "messages": messages, "stream": True}
    client = httpx.AsyncClient(timeout=HERMES_TIMEOUT)
    try:
        request = client.build_request(
            "POST", hermes_chat_url(), headers=auth_headers(api_key), json=request_body
        )
        response = await client.send(request, stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        logger.warning("Hermes request gagal sebelum streaming (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Hermes tidak dapat dijangkau. Periksa gateway dan HERMES_API_URL.") from exc

    if not response.is_success:
        status_code = response.status_code
        await response.aclose()
        await client.aclose()
        logger.warning("Hermes chat returned HTTP %d", status_code)
        if status_code == 401:
            detail = "Autentikasi Hermes gagal. Periksa HERMES_API_KEY di backend."
        elif status_code == 429:
            detail = "Hermes sedang membatasi request. Coba lagi sebentar."
        else:
            detail = f"Hermes menolak request (HTTP {status_code})."
        raise HTTPException(status_code=502, detail=detail)

    logger.info("Chat request diteruskan ke Hermes (message_count=%d)", len(payload.messages))
    return StreamingResponse(
        stream_hermes(response, client),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
