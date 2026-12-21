"""Orchestrate discovery, chunking, embedding, and transactional persistence."""
from __future__ import annotations
import logging
from pathlib import Path
from typing import Any
from .chunker import chunk_document, load_document
from .database import document_hash, is_unchanged, save_document

logger = logging.getLogger(__name__)
SOURCE_TYPES = ("bookabook", "kelaskarya", "karyaraya")

def discover_documents(input_root: Path) -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    for source_type in SOURCE_TYPES:
        folder = input_root / source_type
        if folder.is_dir():
            found.extend((path, source_type) for path in folder.rglob("*.md") if path.is_file())
        else:
            logger.warning("Folder sumber tidak ditemukan: %s", folder)
    return sorted(found, key=lambda item: str(item[0]).casefold())

def run_ingestion(input_root: Path, conn: Any, embedder: Any, target_tokens: int, overlap_tokens: int) -> dict[str, int]:
    files = discover_documents(input_root)
    stats = {"found": len(files), "succeeded": 0, "chunks": 0, "embeddings_succeeded": 0, "embeddings_failed": 0, "unchanged": 0, "failed": 0}
    logger.info("Dokumen ditemukan: %d", len(files))
    for path, source_type in files:
        try:
            doc = load_document(path, source_type)
            digest = document_hash(doc)
            if is_unchanged(conn, str(path.resolve()), digest):
                stats["unchanged"] += 1; stats["succeeded"] += 1
                conn.commit()
                logger.info("Tidak berubah, dilewati: %s", path)
                continue
            chunks = chunk_document(doc.content, target_tokens, overlap_tokens)
            try:
                vectors = embedder.embed([chunk.content for chunk in chunks])
            except Exception:
                stats["embeddings_failed"] += len(chunks)
                raise
            stats["embeddings_succeeded"] += len(vectors); stats["chunks"] += len(chunks)
            save_document(conn, doc, digest, chunks, vectors)
            conn.commit()
            stats["succeeded"] += 1
            logger.info("Berhasil: %s (%d chunks)", path, len(chunks))
        except Exception:
            stats["failed"] += 1
            logger.exception("Gagal memproses dokumen: %s", path)
            try: conn.rollback()
            except Exception: pass
    logger.info("Ringkasan: ditemukan=%d berhasil=%d unchanged=%d gagal=%d chunks=%d embeddings_berhasil=%d embeddings_gagal=%d", stats["found"], stats["succeeded"], stats["unchanged"], stats["failed"], stats["chunks"], stats["embeddings_succeeded"], stats["embeddings_failed"])
    return stats
