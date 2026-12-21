"""Minimal Gemini Embedding API smoke test; does not access PostgreSQL."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

TEXT = "Bookabook menyediakan program pendidikan dan penerbitan buku untuk anak-anak."
DEFAULT_MODEL = "gemini-embedding-001"
DEFAULT_DIMENSION = 768


def main() -> int:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip()
    dimension_value = os.getenv("EMBEDDING_DIMENSION", str(DEFAULT_DIMENSION)).strip()

    if not api_key:
        print("Gagal: GEMINI_API_KEY tidak ditemukan atau kosong di file .env.", file=sys.stderr)
        return 1
    if not model:
        print("Gagal: GEMINI_MODEL kosong di file .env.", file=sys.stderr)
        return 1
    try:
        dimension = int(dimension_value)
    except ValueError:
        print("Gagal: EMBEDDING_DIMENSION harus berupa angka bulat.", file=sys.stderr)
        return 1
    if dimension != DEFAULT_DIMENSION:
        print("Gagal: EMBEDDING_DIMENSION harus 768 untuk pengujian ini.", file=sys.stderr)
        return 1

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.embed_content(
            model=model,
            contents=TEXT,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_DOCUMENT",
                output_dimensionality=dimension,
            ),
        )
        if not response.embeddings or not response.embeddings[0].values:
            raise RuntimeError("API mengembalikan respons tanpa vector embedding.")

        vector = list(response.embeddings[0].values)
        print("Status: BERHASIL")
        print(f"Jumlah dimensi vector: {len(vector)}")
        print(f"5 angka pertama embedding: {vector[:5]}")
        return 0
    except Exception as exc:
        print(f"Gagal menguji Gemini Embedding API: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
