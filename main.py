"""CLI entry point for Bookabook RAG ingestion."""
from __future__ import annotations
import argparse
import logging
import sys
from src.chunker import chunk_document, estimated_tokens, load_document
from src.config import get_settings
from src.database import connect, initialize
from src.embeddings import GeminiEmbedder
from src.ingestion import discover_documents, run_ingestion

def configure_logging(log_file) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=[logging.StreamHandler(), logging.FileHandler(log_file, encoding="utf-8")], force=True)

def dry_run(settings) -> int:
    files = discover_documents(settings.input_root)
    logging.info("Dry-run: dokumen ditemukan=%d", len(files)); total_chunks = 0; errors = 0
    for path, source_type in files:
        try:
            document = load_document(path, source_type)
            chunks = chunk_document(document.content, settings.target_chunk_tokens, settings.overlap_tokens)
            total_chunks += len(chunks)
            logging.info("DRY %s | source=%s | title=%s | url=%s | chunks=%d", path, source_type, document.title, document.source_url or "", len(chunks))
            for chunk in chunks:
                logging.info("  chunk[%d] heading=%s tokens~%d preview=%r", chunk.ordinal, chunk.heading or "", estimated_tokens(chunk.content), chunk.content[:160])
        except Exception:
            errors += 1; logging.exception("Dry-run gagal membaca %s", path)
    logging.info("Ringkasan dry-run: ditemukan=%d berhasil=%d gagal=%d chunks=%d", len(files), len(files)-errors, errors, total_chunks)
    return 1 if errors else 0

def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Markdown Bookabook sources into PostgreSQL/pgvector")
    parser.add_argument("--dry-run", action="store_true", help="Periksa dokumen dan chunking tanpa Gemini atau database")
    args = parser.parse_args(); settings = get_settings(); configure_logging(settings.log_file)
    if args.dry_run: return dry_run(settings)
    if not settings.gemini_api_key:
        logging.error("GEMINI_API_KEY belum dikonfigurasi di .env"); return 2
    if not settings.database_url:
        logging.error("DATABASE_URL belum dikonfigurasi di .env"); return 2
    try:
        conn = connect(settings.database_url)
        conn.execute("SELECT 1").fetchone()
        logging.info("Koneksi PostgreSQL berhasil diuji")
    except Exception:
        logging.exception("Koneksi database gagal; ingestion dibatalkan"); return 2
    try:
        initialize(conn)
        embedder = GeminiEmbedder(settings.gemini_api_key, settings.embedding_model, settings.embedding_dimensions)
        stats = run_ingestion(settings.input_root, conn, embedder, settings.target_chunk_tokens, settings.overlap_tokens)
        return 1 if stats["failed"] else 0
    finally: conn.close()

if __name__ == "__main__": sys.exit(main())
