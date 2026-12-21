"""Read-only hybrid retrieval against public.rag_documents/rag_chunks."""
from __future__ import annotations

import logging
import os
from typing import Any

import psycopg
from pgvector.psycopg import register_vector

logger = logging.getLogger(__name__)
RRF_K = 60


class RetrievalError(RuntimeError):
    """Raised when embedding or retrieval fails."""


def _embed_query(query: str) -> list[float]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-embedding-001").strip()
    dimension_raw = os.getenv("EMBEDDING_DIMENSION", "768").strip()

    if not api_key:
        raise RetrievalError("GEMINI_API_KEY belum dikonfigurasi.")

    try:
        dimensions = int(dimension_raw)
    except ValueError as exc:
        raise RetrievalError(
            "EMBEDDING_DIMENSION harus berupa bilangan bulat."
        ) from exc

    if dimensions != 768:
        raise RetrievalError(
            "EMBEDDING_DIMENSION harus 768 agar cocok dengan vector database."
        )

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.embed_content(
            model=model or "gemini-embedding-001",
            contents=query,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=dimensions,
            ),
        )

        if not response.embeddings or not response.embeddings[0].values:
            raise RetrievalError("Gemini mengembalikan respons embedding kosong.")

        vector = list(response.embeddings[0].values)

        if len(vector) != dimensions:
            raise RetrievalError(
                f"Dimensi embedding Gemini {len(vector)}; "
                f"diharapkan {dimensions}."
            )

        return vector

    except RetrievalError:
        raise
    except Exception as exc:
        logger.exception("Gemini query embedding gagal")
        raise RetrievalError(
            "Gemini Embedding API gagal memproses query."
        ) from exc


HYBRID_SEARCH_SQL = """
WITH vector_candidates AS (
    SELECT
        c.id AS chunk_id,
        c.content,
        c.heading,
        d.source_url,
        d.source_type,
        1.0 - (c.embedding <=> %s::vector) AS similarity
    FROM public.rag_chunks AS c
    JOIN public.rag_documents AS d
        ON d.id = c.document_id
    WHERE (%s::text IS NULL OR d.source_type = %s)
    ORDER BY c.embedding <=> %s::vector
    LIMIT %s
),
vector_ranked AS (
    SELECT
        *,
        row_number() OVER (
            ORDER BY similarity DESC, chunk_id
        ) AS result_rank
    FROM vector_candidates
),
keyword_candidates AS (
    SELECT
        c.id AS chunk_id,
        c.content,
        c.heading,
        d.source_url,
        d.source_type,
        ts_rank_cd(
            c.search_vector,
            plainto_tsquery('english', %s)
        ) AS keyword_score
    FROM public.rag_chunks AS c
    JOIN public.rag_documents AS d
        ON d.id = c.document_id
    WHERE (%s::text IS NULL OR d.source_type = %s)
      AND c.search_vector @@ plainto_tsquery('english', %s)
    ORDER BY keyword_score DESC, c.id
    LIMIT %s
),
keyword_ranked AS (
    SELECT
        *,
        row_number() OVER (
            ORDER BY keyword_score DESC, chunk_id
        ) AS result_rank
    FROM keyword_candidates
),
fused AS (
    SELECT
        chunk_id,
        content,
        heading,
        source_url,
        source_type,
        similarity,
        1.0 / (%s + result_rank) AS rrf_contribution
    FROM vector_ranked

    UNION ALL

    SELECT
        chunk_id,
        content,
        heading,
        source_url,
        source_type,
        NULL::double precision AS similarity,
        1.0 / (%s + result_rank) AS rrf_contribution
    FROM keyword_ranked
)
SELECT
    chunk_id,
    content,
    heading,
    source_url,
    source_type,
    MAX(similarity) AS similarity,
    SUM(rrf_contribution) AS rank_score
FROM fused
GROUP BY
    chunk_id,
    content,
    heading,
    source_url,
    source_type
ORDER BY
    rank_score DESC,
    similarity DESC NULLS LAST,
    chunk_id
LIMIT %s
"""


def search(
    database_url: str,
    query: str,
    source_type: str | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Run vector + full-text retrieval and fuse results using RRF."""

    vector = _embed_query(query)

    candidate_limit = min(max(top_k * 4, top_k), 100)

    params = (
        vector,
        source_type,
        source_type,
        vector,
        candidate_limit,
        query,
        source_type,
        source_type,
        query,
        candidate_limit,
        RRF_K,
        RRF_K,
        top_k,
    )

    try:
        with psycopg.connect(
            database_url,
            connect_timeout=5,
            application_name="bookabook-retrieval-api",
        ) as conn:
            register_vector(conn)
            rows = conn.execute(
                HYBRID_SEARCH_SQL,
                params,
            ).fetchall()

    except Exception as exc:
        logger.exception("Hybrid search database query gagal")
        raise RetrievalError(
            "Query retrieval ke PostgreSQL gagal. "
            "Periksa SSH tunnel dan schema public.rag_*."
        ) from exc

    return [
        {
            "content": row[1],
            "heading": row[2],
            "source_url": row[3],
            "source_type": row[4],
            "similarity": float(row[5]) if row[5] is not None else None,
            "rank_score": float(row[6]),
        }
        for row in rows
    ]