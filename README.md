# Bookabook AI Support — Project Overview

## Overview

Bookabook AI Support is a knowledge-based customer service chatbot for the Bookabook ecosystem. It uses a Retrieval-Augmented Generation (RAG) architecture: user questions are answered by an AI agent, which can retrieve relevant information from the Bookabook knowledge base before responding.

The knowledge base currently covers content collected from:
- Bookabook
- Kelas Karya
- Karya Raya

The ingestion pipeline processes scraped Markdown files, splits their content into chunks, creates embeddings with Gemini (`gemini-embedding-001`, 768 dimensions), and stores the documents, chunks, and embeddings in PostgreSQL with pgvector.

![Bookabook RAG Architecture](./arch.jpeg)


### Main request flow

1. A user sends a question through WhatsApp or the web chat.
2. Hermes Agent receives the conversation.
3. Hermes can call the `bookabook_search` MCP tool when knowledge-base information is needed.
4. The MCP server forwards the search request to the FastAPI Retrieval API.
5. Retrieval API performs hybrid retrieval against PostgreSQL/pgvector.
6. Retrieved context is returned to Hermes, which generates the response for the user.

### Communication channels

| Channel | Request path | Components |
| --- | --- | --- |
| WhatsApp | WhatsApp → WAHA → Bot Bridge → Hermes | WAHA, Bot Bridge, Hermes, MCP, Retrieval API, PostgreSQL |
| Web chat | Browser → `web_api.py` → Hermes | Web API proxy, Hermes, MCP, Retrieval API, PostgreSQL |

The web chat is a separate channel. It does **not** use WAHA or the WhatsApp Bot Bridge. Both channels can use the same Hermes Agent and knowledge base.

### Technology stack

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Knowledge storage | PostgreSQL + pgvector | Stores documents, chunks, and embeddings |
| Embeddings | Gemini `gemini-embedding-001` | Converts text chunks and queries into vectors |
| Retrieval | Python, FastAPI, hybrid search | Finds relevant knowledge-base content |
| Agent | Hermes Agent | Manages conversation and generates answers |
| Tool integration | MCP (`rag_test`) | Exposes `bookabook_search` to Hermes |
| WhatsApp channel | WAHA + Bot Bridge | Receives and sends WhatsApp messages |
| Web channel | FastAPI + HTML/CSS/JavaScript | Provides browser-based chat with streaming responses |

---

# Quick Startup Guide

This is the short startup checklist for an already-configured environment. Run commands in the terminal/environment stated below. Keep each tunnel and server terminal open while using the related channel.

## A. Common services (required by both channels)

### Terminal 1 — PostgreSQL SSH Tunnel (Laptop / PowerShell)

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -L 5433:127.0.0.1:5432 ubuntu@43.157.227.92
```

### Terminal 2 — Retrieval API (Laptop / PowerShell)

```powershell
cd "C:\Users\dodih\OneDrive\Dokumen\Byme\bookabook-ingestion"
.\.venv\Scripts\Activate.ps1
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

### Terminal 3 — Reverse SSH Tunnel (Laptop / PowerShell)

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -R 8001:127.0.0.1:8000 ubuntu@43.157.227.92
```

### Verify common services

Run in Laptop / PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Run in VPS / Ubuntu:

```bash
curl -s http://127.0.0.1:8001/health
hermes mcp test rag_test
```

The VPS health response should report the API as `ok` and the database as `connected`.

## B. Start the WhatsApp channel (only if using WhatsApp)

WAHA, Hermes Gateway, and MCP must already be running on the VPS.

### Terminal 4 — Bot Bridge (VPS / Ubuntu)

```bash
cd ~/rag_test
export WAHA_API_KEY="$(docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^WAHA_API_KEY=' | cut -d= -f2-)"
export API_SERVER_KEY="$(grep '^API_SERVER_KEY=' ~/.hermes/.env | cut -d= -f2-)"
source .venv/bin/activate
uvicorn bot:app --host 0.0.0.0 --port 8765
```

Use this channel when testing the WhatsApp chatbot. WAHA session `test_chatbot` should be `WORKING`.

## C. Start the Web Chat channel (only if using the browser chat)

The web chat does not require WAHA or Bot Bridge. It requires the Hermes API SSH tunnel and the local web proxy.

### Terminal 4 — Hermes API SSH Tunnel (Laptop / PowerShell)

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -L 8642:127.0.0.1:8642 ubuntu@43.157.227.92
```

### Terminal 5 — Web Chat API (Laptop / PowerShell)

Open a new PowerShell terminal:

```powershell
cd "C:\Users\dodih\OneDrive\Dokumen\Byme\bookabook-ingestion"
.\.venv\Scripts\Activate.ps1
python -m uvicorn web_api:app --host 127.0.0.1 --port 8760
```

Open the web chat:

```text
http://127.0.0.1:8760/
```

Check the web proxy health:

```powershell
Invoke-RestMethod http://127.0.0.1:8760/api/health
```

The local `.env` must contain `HERMES_API_URL` and `HERMES_API_KEY` as described in the Web Chat section below. Keep the Hermes tunnel and web API terminals open.

## Startup notes

- Start the PostgreSQL tunnel before the Retrieval API.
- Start the Retrieval API before the reverse SSH tunnel.
- Keep all required tunnel/server terminals open.
- For WhatsApp, start Bot Bridge on the VPS; for web chat, start the Hermes tunnel and `web_api.py` on the laptop.
- Do not start WAHA or Bot Bridge just to use the web chat.
- PostgreSQL, Hermes Gateway, and the MCP server are VPS services and should be running before testing either channel.
- Never commit `.env`, API keys, passwords, or private SSH keys.

---

# Deployment & Startup Guide

# 1. Arsitektur Sistem

Sistem berjalan menggunakan dua lingkungan:

- **VPS:** menjalankan PostgreSQL, WAHA, Hermes Agent, MCP Server, dan Bot Bridge.
- **Laptop lokal:** menjalankan FastAPI Retrieval API dan menjadi penghubung ke PostgreSQL melalui SSH Tunnel.

![Bookabook RAG Architecture](./arch.jpeg)

## 1.1 Daftar Komponen

| Komponen              | Lokasi | Port | Fungsi                                                    |
| --------------------- | ------ | ---: | --------------------------------------------------------- |
| PostgreSQL + pgvector | VPS    | 5432 | Menyimpan dokumen, chunks, dan embedding                  |
| WAHA                  | VPS    | 3000 | Gateway untuk menerima dan mengirim pesan WhatsApp        |
| Hermes API            | VPS    | 8642 | Menjalankan AI Agent                                      |
| MCP Server            | VPS    |    - | Menyediakan tool pencarian knowledge base untuk Hermes    |
| Bot Bridge            | VPS    | 8765 | Menghubungkan webhook WAHA dengan Hermes API              |
| FastAPI Retrieval     | Laptop | 8000 | Menjalankan pencarian informasi menggunakan Hybrid Search |

**Catatan:** Port 5432, 3000, 8642, dan 8765 merupakan port layanan di VPS. Port 8000 merupakan port Retrieval API di laptop. Port 5433 dan 8001 digunakan sebagai endpoint SSH Tunnel.

---

# 2. Persiapan

Sebelum menjalankan sistem, pastikan perangkat memiliki kebutuhan berikut.

## 2.1 Persiapan Laptop

- Windows 10/11.
- Python 3.11 atau lebih baru.
- OpenSSH Client.
- Koneksi internet.
- Private SSH Key untuk mengakses VPS.
- Folder project `bookabook-ingestion`.
- Virtual environment Python dan dependencies sudah terpasang.

## 2.2 Persiapan VPS

- Ubuntu Server.
- Akses SSH.
- Docker.
- PostgreSQL dan pgvector.
- WAHA.
- Hermes Agent.
- Project `rag_test`.

## 2.3 Informasi Koneksi

| Informasi                  | Nilai                    |
| -------------------------- | ------------------------ |
| VPS Host                   | `43.157.227.92`          |
| VPS User                   | `ubuntu`                 |
| SSH Key                    | `~/.ssh/rakspace_jihyoo` |
| Database                   | `rag_test`               |
| WAHA Session               | `test_chatbot`           |
| Project MCP dan Bot Bridge | `~/rag_test`             |

Jangan memasukkan API key, password, atau private SSH key ke dalam dokumentasi maupun repository publik.

---

# 3. Pemeriksaan Layanan Sebelum Startup

Sebelum menjalankan aplikasi, lakukan pengecekan untuk memastikan semua layanan yang berada di VPS sudah tersedia.

## 3.1 Masuk ke VPS

Buka PowerShell di laptop.

Jalankan:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" ubuntu@43.157.227.92
```

Jika berhasil, terminal akan masuk ke server Ubuntu.

Seluruh perintah pada bagian pemeriksaan VPS berikutnya dijalankan di terminal ini.

## 3.2 Periksa PostgreSQL

Periksa status PostgreSQL:

```bash
sudo systemctl status postgresql
```

Pastikan status menunjukkan:

```text
active (running)
```

Periksa apakah database tersedia:

```bash
sudo -u postgres psql -l
```

Pastikan database `rag_test` muncul.

Periksa ekstensi pgvector:

```bash
sudo -u postgres psql -d rag_test -c "SELECT extversion FROM pg_extension WHERE extname = 'vector';"
```

Jika berhasil, akan muncul versi ekstensi `vector`.

Periksa tabel knowledge base:

```bash
sudo -u postgres psql -d rag_test -c "\dt public.*"
```

Pastikan tabel berikut tersedia:

- `rag_documents`
- `rag_chunks`

Jika PostgreSQL tidak aktif, jangan lanjut ke tahap startup sebelum layanan database diperiksa.

## 3.3 Periksa WAHA

Periksa container Docker:

```bash
docker ps --filter name=waha
```

Pastikan container `waha` berstatus `Up`.

Periksa apakah konfigurasi API key tersedia tanpa menampilkan nilainya:

```bash
docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -q '^WAHA_API_KEY=' && echo "WAHA API KEY AVAILABLE" || echo "WAHA API KEY MISSING"
```

Ambil API key ke environment variable:

```bash
export WAHA_API_KEY="$(docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^WAHA_API_KEY=' | cut -d= -f2-)"
```

Pastikan API key berhasil dibaca:

```bash
test -n "$WAHA_API_KEY" && echo "WAHA OK" || echo "WAHA MISSING"
```

Periksa session WAHA:

```bash
curl -s -H "X-Api-Key: $WAHA_API_KEY" http://127.0.0.1:3000/api/sessions/test_chatbot
```

Pastikan session `test_chatbot` berstatus:

```text
WORKING
```

Session `default` tidak digunakan dalam konfigurasi chatbot ini.

## 3.4 Periksa Hermes Agent

Periksa status Hermes Gateway:

```bash
hermes gateway status
```

Pastikan gateway berjalan.

Periksa apakah konfigurasi API key tersedia:

```bash
grep -q '^API_SERVER_KEY=' ~/.hermes/.env && echo "HERMES API KEY AVAILABLE" || echo "HERMES API KEY MISSING"
```

Ambil API key ke environment variable:

```bash
export API_SERVER_KEY="$(grep '^API_SERVER_KEY=' ~/.hermes/.env | cut -d= -f2-)"
```

Periksa endpoint Hermes API:

```bash
curl -s -o /dev/null -w "HTTP %{http_code}\n" \
-H "Authorization: Bearer $API_SERVER_KEY" \
http://127.0.0.1:8642/v1/models
```

Target:

```text
HTTP 200
```

Jika mendapatkan HTTP 401, periksa kembali API key dan konfigurasi autentikasi Hermes.

## 3.5 Periksa MCP Server

Periksa daftar MCP yang terdaftar di Hermes:

```bash
hermes mcp list
```

Pastikan MCP berikut terdaftar:

```text
rag_test
```

Lakukan pengujian MCP:

```bash
hermes mcp test rag_test
```

Pastikan pengujian berhasil.

MCP Server dijalankan dan dikelola oleh Hermes. Tidak perlu menjalankan `server.py` secara manual ketika Hermes sudah mengelolanya.

## 3.6 Periksa Project Bot Bridge

Periksa folder project:

```bash
ls -lah ~/rag_test
```

Pastikan file dan folder berikut tersedia:

```text
rag_test/
├── bot.py
├── server.py
├── .venv/
└── AGENTS.md
```

Periksa apakah file Python dapat dikompilasi:

```bash
cd ~/rag_test
source .venv/bin/activate
python -m py_compile bot.py server.py
```

Jika tidak muncul error, sintaks kedua file Python berhasil diperiksa.

---

# 4. Konfigurasi Retrieval API

Retrieval API berjalan di laptop dan berkomunikasi dengan PostgreSQL yang berada di VPS melalui SSH Tunnel.

## 4.1 Periksa Folder Project

Buka PowerShell baru.

Masuk ke folder project:

```powershell
cd "C:\Users\dodih\OneDrive\Dokumen\Byme\bookabook-ingestion"
```

Aktifkan virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Pastikan virtual environment berhasil aktif.

## 4.2 Periksa File Environment

Pastikan file `.env` tersedia di folder project.

Konfigurasi yang dibutuhkan:

```env
GEMINI_API_KEY=your_gemini_api_key
DATABASE_URL=postgresql://user:password@127.0.0.1:5433/rag_test
GEMINI_MODEL=gemini-embedding-001
EMBEDDING_DIMENSION=768
```

Keterangan:

| Environment           | Fungsi                                        |
| --------------------- | --------------------------------------------- |
| `GEMINI_API_KEY`      | Autentikasi layanan Gemini untuk embedding    |
| `DATABASE_URL`        | Koneksi ke PostgreSQL melalui port lokal 5433 |
| `GEMINI_MODEL`        | Model embedding yang digunakan                |
| `EMBEDDING_DIMENSION` | Dimensi embedding sebesar 768                 |

Gunakan kredensial database dan API key yang sudah dikonfigurasi. Jangan mengganti nilai yang sudah benar dengan placeholder di atas.

**Penting:** Port `5433` baru dapat diakses setelah PostgreSQL SSH Tunnel aktif.

---

# 5. Menjalankan Sistem

Setelah semua pemeriksaan selesai, jalankan layanan sesuai urutan berikut.

Sistem membutuhkan empat terminal aktif.

## Terminal 1 — PostgreSQL SSH Tunnel

**Lokasi:** Laptop (PowerShell)

Buka PowerShell baru.

Jalankan:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -L 5433:127.0.0.1:5432 ubuntu@43.157.227.92
```

Fungsi tunnel:

```text
Laptop :5433  --->  VPS :5432
```

Tunnel ini memungkinkan Retrieval API di laptop mengakses PostgreSQL di VPS.

Jika berhasil, terminal akan masuk ke shell VPS.

Biarkan terminal tetap terbuka.

Jangan menutup terminal ini selama Retrieval API masih digunakan.

## Terminal 2 — FastAPI Retrieval API

**Lokasi:** Laptop (PowerShell)

Buka PowerShell baru.

Masuk ke folder project:

```powershell
cd "C:\Users\dodih\OneDrive\Dokumen\Byme\bookabook-ingestion"
```

Aktifkan virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Jalankan Retrieval API:

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Jika berhasil, Uvicorn akan menampilkan informasi bahwa aplikasi berjalan di:

```text
http://127.0.0.1:8000
```

Periksa dokumentasi API melalui browser:

```text
http://127.0.0.1:8000/docs
```

Periksa health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Pastikan API memberikan respons sehat.

Biarkan terminal tetap terbuka.

## Terminal 3 — Reverse SSH Tunnel

**Lokasi:** Laptop (PowerShell)

Buka PowerShell baru.

Jalankan:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -R 8001:127.0.0.1:8000 ubuntu@43.157.227.92
```

Fungsi tunnel:

```text
VPS :8001  --->  Laptop :8000
```

Tunnel ini memungkinkan MCP Server di VPS mengakses Retrieval API yang berjalan di laptop.

Pastikan Terminal 2 sudah menjalankan Retrieval API sebelum mengaktifkan tunnel ini.

Biarkan terminal tetap terbuka.

## Terminal 4 — Bot Bridge

**Lokasi:** VPS (Ubuntu)

Buka PowerShell baru di laptop.

Masuk ke VPS:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" ubuntu@43.157.227.92
```

Masuk ke folder project:

```bash
cd ~/rag_test
```

Ambil API key WAHA:

```bash
export WAHA_API_KEY="$(docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^WAHA_API_KEY=' | cut -d= -f2-)"
```

Ambil API key Hermes:

```bash
export API_SERVER_KEY="$(grep '^API_SERVER_KEY=' ~/.hermes/.env | cut -d= -f2-)"
```

Periksa kedua environment variable:

```bash
test -n "$WAHA_API_KEY" && echo "WAHA OK" || echo "WAHA MISSING"
test -n "$API_SERVER_KEY" && echo "HERMES OK" || echo "HERMES MISSING"
```

Pastikan keduanya menampilkan:

```text
WAHA OK
HERMES OK
```

Aktifkan virtual environment:

```bash
source .venv/bin/activate
```

Jalankan Bot Bridge:

```bash
uvicorn bot:app --host 0.0.0.0 --port 8765
```

Jika berhasil, akan muncul:

```text
Application startup complete.
```

Bot Bridge sekarang siap menerima webhook dari WAHA.

Biarkan terminal tetap terbuka.

---

# 6. Verifikasi Koneksi Antar-Komponen

Setelah keempat terminal aktif, lakukan pengecekan koneksi.

## 6.1 Periksa Retrieval API dari VPS

Buka terminal VPS baru atau gunakan shell VPS lain.

Jalankan:

```bash
curl -s http://127.0.0.1:8001/health
```

Endpoint ini menguji koneksi dari VPS menuju Retrieval API melalui reverse SSH Tunnel.

Target respons:

```json
{
  "status": "ok",
  "api": "ok",
  "database": "connected"
}
```

Pastikan database menunjukkan status `connected`.

## 6.2 Periksa WAHA Session

Di VPS:

```bash
curl -s -H "X-Api-Key: $WAHA_API_KEY" http://127.0.0.1:3000/api/sessions/test_chatbot
```

Pastikan session tetap `WORKING`.

## 6.3 Periksa Hermes API

Di VPS:

```bash
curl -s -o /dev/null -w "HTTP %{http_code}\n" \
-H "Authorization: Bearer $API_SERVER_KEY" \
http://127.0.0.1:8642/v1/models
```

Target:

```text
HTTP 200
```

## 6.4 Periksa MCP

Di VPS:

```bash
hermes mcp test rag_test
```

Pastikan MCP berhasil diuji.

---

# 7. Pengujian Chatbot WhatsApp

Setelah seluruh layanan berjalan dan koneksi berhasil diperiksa:

1. Pastikan WAHA session `test_chatbot` berstatus `WORKING`.
2. Pastikan Bot Bridge menampilkan `Application startup complete`.
3. Kirim pesan dari WhatsApp ke nomor chatbot.
4. Pastikan webhook WAHA diterima oleh Bot Bridge.
5. Pastikan indikator typing muncul.
6. Pastikan Hermes memproses pesan.
7. Pastikan Hermes menggunakan MCP `bookabook_search` untuk mencari informasi knowledge base jika pertanyaan membutuhkan informasi Bookabook.
8. Pastikan jawaban dikirim kembali ke WhatsApp.

Contoh pengujian:

```text
User:
Apa itu Book By Me?

Chatbot:
Memberikan penjelasan berdasarkan informasi yang tersedia
di knowledge base Bookabook.
```

Periksa log Bot Bridge.

Jika webhook berhasil diproses, biasanya akan muncul:

```text
POST /webhook HTTP/1.1 200 OK
```

HTTP 200 menunjukkan webhook berhasil ditangani oleh aplikasi. Tetap pastikan pesan balasan benar-benar diterima di WhatsApp.

---

# 8. Troubleshooting

| Masalah                                   | Kemungkinan Penyebab                               | Pemeriksaan                        |
| ----------------------------------------- | -------------------------------------------------- | ---------------------------------- |
| PostgreSQL tidak aktif                    | Service database berhenti                          | `sudo systemctl status postgresql` |
| Database tidak ditemukan                  | Nama database atau konfigurasi salah               | `sudo -u postgres psql -l`         |
| pgvector tidak tersedia                   | Ekstensi belum aktif                               | Periksa `pg_extension`             |
| WAHA container berhenti                   | Docker container tidak berjalan                    | `docker ps -a --filter name=waha`  |
| WAHA HTTP 401                             | API key kosong atau salah                          | Ambil ulang `WAHA_API_KEY`         |
| Session WAHA tidak WORKING                | Session WhatsApp terputus                          | Periksa session `test_chatbot`     |
| Hermes HTTP 401                           | API key tidak sesuai                               | Periksa `API_SERVER_KEY`           |
| MCP gagal dijalankan                      | Konfigurasi atau koneksi Retrieval API bermasalah  | `hermes mcp test rag_test`         |
| Retrieval API tidak bisa diakses          | FastAPI belum berjalan                             | Periksa Terminal 2                 |
| Database disconnected                     | PostgreSQL Tunnel tidak aktif                      | Periksa Terminal 1                 |
| VPS tidak bisa mengakses port 8001        | Reverse SSH Tunnel tidak aktif                     | Periksa Terminal 3                 |
| Webhook HTTP 500                          | Terjadi error pada Bot Bridge                      | Periksa traceback di Terminal 4    |
| Webhook HTTP 200 tetapi tidak ada balasan | Pengiriman pesan atau pemrosesan Hermes bermasalah | Periksa log Bot Bridge dan Hermes  |
| Gemini API error                          | API key atau kuota bermasalah                      | Periksa konfigurasi Gemini         |

## 8.1 Pemeriksaan Port

Untuk memeriksa port yang sedang digunakan di VPS:

```bash
sudo ss -lntp
```

Untuk memeriksa proses Bot Bridge:

```bash
pgrep -af "uvicorn bot:app"
```

Jangan menjalankan Bot Bridge kedua jika port `8765` masih digunakan oleh proses sebelumnya.

## 8.2 Jika Bot Bridge Mengalami Error

Periksa pesan error pada terminal yang menjalankan:

```bash
uvicorn bot:app --host 0.0.0.0 --port 8765
```

Perhatikan traceback Python yang muncul sebelum HTTP 500.

Jangan hanya melihat status HTTP, karena status tersebut tidak menjelaskan penyebab error.

---

# 9. Catatan Operasional

1. PostgreSQL, WAHA, dan Hermes Agent berjalan di VPS.
2. MCP Server dikelola oleh Hermes.
3. Bot Bridge berjalan di VPS dan menjadi penghubung WAHA dengan Hermes API.
4. FastAPI Retrieval API berjalan di laptop.
5. Laptop harus tetap menyala dan terhubung ke internet selama Retrieval API digunakan.
6. PostgreSQL SSH Tunnel dan Reverse SSH Tunnel harus tetap aktif selama sistem berjalan.
7. Environment variable yang menggunakan `export` hanya berlaku pada terminal tersebut dan proses turunannya.
8. Jika terminal Bot Bridge ditutup, environment variable perlu dimuat kembali sebelum menjalankan ulang aplikasi.
9. Jangan menjalankan dua proses Bot Bridge pada port yang sama.
10. Jangan membagikan file `.env`, API key, password database, atau private SSH key.

---

# 10. Urutan Startup Singkat

Jika seluruh layanan sudah tersedia dan konfigurasi tidak berubah, urutan menjalankan sistem adalah:

| Urutan | Terminal            | Komponen              | Status yang Diharapkan            |
| -----: | ------------------- | --------------------- | --------------------------------- |
|      1 | Laptop - PowerShell | PostgreSQL SSH Tunnel | SSH terhubung                     |
|      2 | Laptop - PowerShell | FastAPI Retrieval API | API berjalan di port 8000         |
|      3 | Laptop - PowerShell | Reverse SSH Tunnel    | Port VPS 8001 terhubung ke laptop |
|      4 | VPS - Ubuntu        | Bot Bridge            | Application startup complete      |

Sebelum menjalankan urutan tersebut, pastikan PostgreSQL, WAHA, Hermes Gateway, dan MCP sudah aktif di VPS.

**Sistem dinyatakan siap digunakan apabila:**

- PostgreSQL dapat diakses.
- WAHA session `test_chatbot` berstatus `WORKING`.
- Hermes API merespons HTTP 200.
- MCP `rag_test` berhasil diuji.
- Retrieval API dapat diakses dari VPS.
- Bot Bridge berhasil berjalan.
- Chatbot dapat menerima dan mengirim pesan WhatsApp.

---

# 11. Web Chat Bookabook AI Support

Web chat merupakan channel terpisah dari WAHA/Bot Bridge dan Retrieval API. Browser hanya mengakses FastAPI proxy pada origin yang sama. Proxy meneruskan percakapan ke Hermes Agent dengan model `hermes-agent`, SSE streaming, dan system prompt layanan yang sama dengan Bot Bridge. Hermes tetap memakai MCP/knowledge base yang telah dikonfigurasi di sisi gateway.

## Struktur terkait web

```text
api.py                 # Retrieval API yang sudah ada
bot.py                 # WAHA/Bot Bridge yang sudah ada
web_api.py             # proxy Hermes dan static web server
src/retrieval.py       # retrieval yang sudah ada
web/
├── index.html
├── css/style.css
└── js/app.js
```

## Konfigurasi dan instalasi

Pastikan `.env` (sudah masuk `.gitignore`) berisi konfigurasi backend berikut. Jangan salin API key ke file frontend atau membagikan file `.env`.

```ini
HERMES_API_URL=http://127.0.0.1:8642/v1/chat/completions
HERMES_API_KEY=your_hermes_api_key
```

Aktifkan SSH tunnel yang meneruskan Hermes gateway ke port lokal `8642`, kemudian di root project:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Key di project ini terpisah dari environment variable `API_SERVER_KEY` yang dipakai Bot Bridge. Isi `HERMES_API_KEY` dengan credential Hermes yang sesuai; proxy web tidak membaca WAHA key.

## Menjalankan dan membuka web chat

```powershell
python -m uvicorn web_api:app --host 127.0.0.1 --port 8760
```

Buka `http://127.0.0.1:8760/` di browser. UI mendukung percakapan baru, Enter untuk mengirim, Shift+Enter untuk baris baru, dan menampilkan potongan jawaban selama stream berlangsung. Tidak perlu menjalankan server frontend terpisah.

## Endpoint web

| Method | Path | Fungsi |
| --- | --- | --- |
| `GET` | `/api/health` | Memeriksa konfigurasi dan ketersediaan Hermes melalui `/v1/models`. |
| `POST` | `/api/chat` | Meneruskan riwayat chat ke Hermes dan mengembalikan SSE. |

Body `/api/chat` menggunakan daftar pesan berformat role/content:

```json
{
  "messages": [
    {"role": "user", "content": "Apa itu program ByMe?"}
  ]
}
```

## Pengujian manual

Dengan tunnel dan proxy berjalan, cek health:

```powershell
Invoke-RestMethod http://127.0.0.1:8760/api/health
```

Kirim pertanyaan dan lihat potongan SSE:

```powershell
curl.exe -N -X POST http://127.0.0.1:8760/api/chat `
  -H "Content-Type: application/json" `
  -H "Accept: text/event-stream" `
  -d '{"messages":[{"role":"user","content":"Apa itu program ByMe?"}]}'
```

Backend tidak mencatat API key dan menampilkan pesan konfigurasi aman bila key kosong. Browser tidak menerima atau menyimpan credential Hermes. Log proxy tersimpan di `logs/web_api.log`.
