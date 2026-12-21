# bookabook-ingestion

Pipeline Python untuk memasukkan Markdown hasil scraping Bookabook ke PostgreSQL + pgvector sebagai knowledge base RAG. Struktur dibuat modular agar retrieval atau integrasi Hermes dapat ditambahkan kemudian.

## Persyaratan

- Python 3.11+
- PostgreSQL 16 dengan ekstensi pgvector 0.6.0 tersedia
- Gemini API key dengan akses ke `gemini-embedding-001`

## Setup

Buat virtual environment dan install dependency di dalamnya:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Tambahkan nilai berikut ke `.env` yang tidak di-commit:

```dotenv
GEMINI_API_KEY=your_gemini_api_key
DATABASE_URL=postgresql://user:password@localhost:5432/your_database
```

Kredensial tidak disimpan dalam source code. Secara default input dibaca dari `output/bookabook`, `output/kelaskarya`, dan `output/karyaraya` relatif terhadap root project. Ganti root dengan environment variable `INPUT_ROOT` bila perlu. Hanya file `.md` yang dipindai secara recursive; folder sumber tidak dimodifikasi.

## Dry-run

```powershell
python main.py --dry-run
```

Dry-run menampilkan jumlah dokumen, title, URL, perkiraan token dan preview chunk. Ia tidak membuat koneksi database dan tidak memanggil Gemini. Log ditulis ke `logs/ingestion.log`.

## Menjalankan ingestion

Pastikan konfigurasi `.env` benar, lalu jalankan:

```powershell
python main.py
```

CLI menguji koneksi PostgreSQL terlebih dahulu (`SELECT 1`). Jika gagal, proses berhenti sebelum schema initialization dan ingestion. Setelah koneksi berhasil, pipeline menyiapkan tabel bila belum ada, memindai sumber, membuat embedding, dan menyimpan setiap dokumen beserta seluruh chunk dalam transaksi.

`knowledge_documents` menyimpan source path, source type, title, URL, YAML metadata dan SHA-256 content hash. `knowledge_chunks` menyimpan chunk, heading, metadata, URL, `VECTOR(768)` dan generated `search_vector` untuk full-text search. Perubahan tabel bersifat additive (`CREATE ... IF NOT EXISTS`); tidak ada perintah penghapusan tabel atau database.

Dokumen yang hash-nya tidak berubah dilewati tanpa embedding baru. Dokumen yang berubah akan di-embed terlebih dahulu, lalu dokumen dan chunks terkait diperbarui dalam satu transaksi. Kegagalan satu dokumen dicatat dan pemrosesan file lain diteruskan.

## Chunking dan embedding

Frontmatter YAML diekstrak, `title` diambil dari metadata lalu heading pertama atau nama file, dan `source_url` (atau `url`) dipertahankan. Chunking mengikuti section heading Markdown dengan target sekitar 500 token dan overlap sekitar 75 token. Estimasi token berbasis panjang teks (sekitar empat karakter per token), jadi jumlah aktual dapat berbeda dari tokenizer Gemini. Heading dipertahankan bersama bagian kontennya.

Embedding memakai `gemini-embedding-001`, task `RETRIEVAL_DOCUMENT`, output 768 dimensi, batch dan retry exponential backoff untuk API error termasuk rate limit. Log ada di `logs/ingestion.log`.

## Retrieval API

API FastAPI membaca `public.rag_documents` dan `public.rag_chunks`; endpoint hanya menjalankan query baca. Pastikan `.env` berisi `DATABASE_URL` yang mengarah ke port lokal SSH tunnel, serta `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-embedding-001`, dan `EMBEDDING_DIMENSION=768`.

Aktifkan tunnel SSH terlebih dahulu, lalu jalankan API dari root project:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

`GET /health` memeriksa koneksi PostgreSQL. `POST /search` menerima `query`, optional `source_type`, dan `top_k` (1–20). Retrieval membuat query embedding bertipe `RETRIEVAL_QUERY`, menggabungkan vector cosine search dan PostgreSQL full-text search menggunakan Reciprocal Rank Fusion, lalu mengembalikan `similarity` dan `rank_score` per hasil.

Contoh request:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/search `
  -ContentType 'application/json' `
  -Body '{"query":"Apa itu program ByMe?","source_type":null,"top_k":5}'
```

SQL mengasumsikan `rag_documents(id, source_type, source_url)` dan `rag_chunks(id, document_id, content, heading, source_url, embedding)`. Sesuaikan nama kolom di `src/retrieval.py` bila schema aktual berbeda. Log API ditulis ke `logs/api.log`.
