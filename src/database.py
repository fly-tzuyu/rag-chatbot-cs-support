"""PostgreSQL persistence using psycopg 3 and pgvector."""

from __future__ import annotations

import json
import hashlib
from typing import Any

import psycopg
from pgvector.psycopg import register_vector


SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.rag_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_path TEXT UNIQUE NOT NULL,
    source_type VARCHAR(50) NOT NULL,
    title VARCHAR(255),
    source_url TEXT,
    content_hash VARCHAR(64),
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.rag_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.rag_documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    heading TEXT,
    token_count INTEGER,
    embedding VECTOR(768),
    search_vector TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', COALESCE(content, ''))
    ) STORED,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_embedding
ON public.rag_chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_search
ON public.rag_chunks USING GIN (search_vector);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_document
ON public.rag_chunks(document_id);
"""


def connect(database_url: str) -> psycopg.Connection:
    return psycopg.connect(database_url, connect_timeout=10)


def initialize(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        for statement in SCHEMA.split(";"):
            if statement.strip():
                cur.execute(statement)

    conn.commit()
    register_vector(conn)


def document_hash(document: Any) -> str:
    payload = json.dumps(
        {
            "content": document.content,
            "title": document.title,
            "source_type": document.source_type,
            "source_url": document.source_url,
            "metadata": document.metadata,
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )

    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def is_unchanged(
    conn: psycopg.Connection,
    source_path: str,
    content_hash: str,
) -> bool:

    row = conn.execute(
        """
        SELECT content_hash
        FROM public.rag_documents
        WHERE source_path = %s
        """,
        (source_path,),
    ).fetchone()

    return bool(row and row[0] == content_hash)


def save_document(
    conn: psycopg.Connection,
    document: Any,
    content_hash: str,
    chunks: list[Any],
    vectors: list[list[float]],
) -> None:

    if len(chunks) != len(vectors):
        raise ValueError(
            "Jumlah embedding tidak sama dengan jumlah chunk"
        )

    metadata = json.dumps(
        document.metadata,
        ensure_ascii=False,
        default=str,
    )

    with conn.transaction():

        row = conn.execute(
            """
            INSERT INTO public.rag_documents (
                source_path,
                source_type,
                title,
                source_url,
                metadata,
                content_hash
            )
            VALUES (%s, %s, %s, %s, %s::jsonb, %s)

            ON CONFLICT (source_path)
            DO UPDATE SET
                source_type = EXCLUDED.source_type,
                title = EXCLUDED.title,
                source_url = EXCLUDED.source_url,
                metadata = EXCLUDED.metadata,
                content_hash = EXCLUDED.content_hash,
                updated_at = NOW()

            RETURNING id
            """,
            (
                str(document.path.resolve()),
                document.source_type,
                document.title,
                document.source_url,
                metadata,
                content_hash,
            ),
        ).fetchone()

        doc_id = row[0]

        conn.execute(
            """
            DELETE FROM public.rag_chunks
            WHERE document_id = %s
            """,
            (doc_id,),
        )

        for chunk, vector in zip(chunks, vectors):

            conn.execute(
                """
                INSERT INTO public.rag_chunks (
                    document_id,
                    chunk_index,
                    content,
                    heading,
                    token_count,
                    metadata,
                    embedding
                )
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                """,
                (
                    doc_id,
                    chunk.ordinal,
                    chunk.content,
                    chunk.heading,
                    getattr(chunk, "token_count", None),
                    metadata,
                    vector,
                ),
            )