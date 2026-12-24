# Bookabook AI Support — Project Overview

## Overview

Bookabook AI Support is a knowledge-based customer service chatbot for the Bookabook ecosystem. It uses a Retrieval-Augmented Generation (RAG) architecture: an AI agent can retrieve relevant information from the Bookabook knowledge base before generating a response.

The current knowledge base contains scraped content from:
- Bookabook
- Kelas Karya
- Karya Raya

The ingestion pipeline processes scraped Markdown files, splits their content into chunks, generates embeddings using Gemini (`gemini-embedding-001`, 768 dimensions), and stores documents, chunks, and embeddings in PostgreSQL with pgvector.

![Bookabook RAG Architecture](.arch.jpeg)

### Main request flow

1. A user sends a question through WhatsApp or the web chat.
2. Hermes Agent receives the conversation.
3. When knowledge-base information is needed, Hermes can call the `bookabook_search` MCP tool.
4. The MCP server forwards the search request to the FastAPI Retrieval API.
5. The Retrieval API performs hybrid search against PostgreSQL/pgvector.
6. The retrieved context is returned to Hermes, which generates the response.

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
| Embeddings | Gemini `gemini-embedding-001` | Converts document chunks and search queries into vectors |
| Retrieval | Python, FastAPI, hybrid search | Finds relevant knowledge-base content |
| Agent | Hermes Agent | Manages conversations and generates answers |
| Tool integration | MCP (`rag_test`) | Exposes `bookabook_search` to Hermes |
| WhatsApp channel | WAHA + Bot Bridge | Receives and sends WhatsApp messages |
| Web channel | FastAPI + HTML/CSS/JavaScript | Provides browser-based chat with streaming responses |

### Repository structure

```text
bookabook-ingestion/
├── output/
│   ├── bookabook/       # Scraped Bookabook Markdown files
│   ├── kelaskarya/      # Scraped Kelas Karya Markdown files
│   └── karyaraya/       # Scraped Karya Raya Markdown files
├── src/
│   ├── chunker.py
│   ├── config.py
│   ├── database.py
│   ├── embeddings.py
│   ├── ingestion.py
│   └── retrieval.py
├── web/
│   ├── index.html
│   ├── css/style.css
│   └── js/app.js
├── api.py               # Retrieval API
├── web_api.py           # Web chat proxy to Hermes
├── main.py              # Knowledge-base ingestion entry point
└── requirements.txt
```

---

# Quick Startup Guide

This section is a quick-start checklist for an environment that has already been configured. Run each command in the terminal and environment specified below. Keep each tunnel and server terminal open while the corresponding channel is in use.

## A. Common services (required by both channels)

### Terminal 1 — PostgreSQL SSH tunnel (Laptop / PowerShell)

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -L 5433:127.0.0.1:5432 ubuntu@43.157.227.92
```

### Terminal 2 — Retrieval API (Laptop / PowerShell)

```powershell
cd "C:\Users\dodih\OneDrive\Dokumen\Byme\bookabook-ingestion"
.\.venv\Scripts\Activate.ps1
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

### Terminal 3 — Reverse SSH tunnel (Laptop / PowerShell)

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -R 8001:127.0.0.1:8000 ubuntu@43.157.227.92
```

### Verify the common services

Run on the laptop in PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Run on the VPS in Ubuntu:

```bash
curl -s http://127.0.0.1:8001/health
hermes mcp test rag_test
```

The VPS health response should report the API as `ok` and the database as `connected`.

## B. Start the WhatsApp channel (only when using WhatsApp)

WAHA, Hermes Gateway, and MCP must already be running on the VPS.

### Terminal 4 — Bot Bridge (VPS / Ubuntu)

```bash
cd ~/rag_test
export WAHA_API_KEY="$(docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^WAHA_API_KEY=' | cut -d= -f2-)"
export API_SERVER_KEY="$(grep '^API_SERVER_KEY=' ~/.hermes/.env | cut -d= -f2-)"
source .venv/bin/activate
uvicorn bot:app --host 0.0.0.0 --port 8765
```

Use this channel when testing the WhatsApp chatbot. The WAHA session `test_chatbot` should have the status `WORKING`.

## C. Start the Web Chat channel (only when using the browser chat)

The web chat does not require WAHA or the Bot Bridge. It requires the Hermes API SSH tunnel and the local web proxy.

### Terminal 4 — Hermes API SSH tunnel (Laptop / PowerShell)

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

Open the web chat in a browser:

```text
http://127.0.0.1:8760/
```

Check the web proxy health:

```powershell
Invoke-RestMethod http://127.0.0.1:8760/api/health
```

The local `.env` file must contain `HERMES_API_URL` and `HERMES_API_KEY`, as described in the Web Chat section below. Keep the Hermes tunnel and web API terminals open.

## Startup notes

- Start the PostgreSQL tunnel before starting the Retrieval API.
- Start the Retrieval API before starting the reverse SSH tunnel.
- Keep all required tunnel and server terminals open.
- For WhatsApp, start the Bot Bridge on the VPS. For web chat, start the Hermes tunnel and `web_api.py` on the laptop.
- Do not start WAHA or the Bot Bridge just to use the web chat.
- PostgreSQL, Hermes Gateway, and the MCP server are VPS services and must be running before either channel is tested.
- Never commit `.env` files, API keys, passwords, or private SSH keys.

---

# Deployment & Startup Guide

# 1. System Architecture

The system runs across two environments:

- **VPS:** runs PostgreSQL, WAHA, Hermes Agent, the MCP server, and the Bot Bridge.
- **Local laptop:** runs the FastAPI Retrieval API and connects to PostgreSQL through an SSH tunnel.

![Bookabook RAG Architecture](./arch.jpeg)

## 1.1 Component overview

| Component | Location | Port | Responsibility |
| --- | --- | ---: | --- |
| PostgreSQL + pgvector | VPS | 5432 | Stores documents, chunks, and embeddings |
| WAHA | VPS | 3000 | Gateway for receiving and sending WhatsApp messages |
| Hermes API | VPS | 8642 | Runs the AI Agent API |
| MCP server | VPS | — | Provides knowledge-base search tools to Hermes |
| Bot Bridge | VPS | 8765 | Connects WAHA webhooks to the Hermes API |
| FastAPI Retrieval API | Laptop | 8000 | Performs hybrid knowledge-base search |

**Note:** Ports 5432, 3000, 8642, and 8765 are service ports on the VPS. Port 8000 is the Retrieval API port on the laptop. Ports 5433 and 8001 are used by SSH tunnels.

---

# 2. Prerequisites

Before starting the system, make sure the following requirements are available.

## 2.1 Laptop requirements

- Windows 10/11.
- Python 3.11 or later.
- OpenSSH Client.
- Internet connection.
- Private SSH key for VPS access.
- The `bookabook-ingestion` project directory.
- Python virtual environment and project dependencies already installed.

## 2.2 VPS requirements

- Ubuntu Server.
- SSH access.
- Docker.
- PostgreSQL and pgvector.
- WAHA.
- Hermes Agent.
- The `rag_test` project.

## 2.3 Connection details

| Item | Value |
| --- | --- |
| VPS host | `43.157.227.92` |
| VPS user | `ubuntu` |
| SSH key | `~/.ssh/rakspace_jihyoo` |
| Database | `rag_test` |
| WAHA session | `test_chatbot` |
| MCP and Bot Bridge project | `~/rag_test` |

Do not include API keys, passwords, or private SSH keys in documentation or public repositories.

---

# 3. Pre-Startup Service Checks

Before starting the application, verify that the services hosted on the VPS are available.

## 3.1 Connect to the VPS

Open PowerShell on the laptop.

Run:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" ubuntu@43.157.227.92
```

After a successful connection, the terminal will open a shell on the Ubuntu server.

Run all VPS checks in this section from that SSH session.

## 3.2 Check PostgreSQL

Check the PostgreSQL service status:

```bash
sudo systemctl status postgresql
```

The expected status is:

```text
active (running)
```

Check that the database exists:

```bash
sudo -u postgres psql -l
```

Make sure the `rag_test` database is listed.

Check the pgvector extension:

```bash
sudo -u postgres psql -d rag_test -c "SELECT extversion FROM pg_extension WHERE extname = 'vector';"
```

A successful query returns the installed `vector` extension version.

Check the knowledge-base tables:

```bash
sudo -u postgres psql -d rag_test -c "\dt public.*"
```

Make sure these tables are available:

- `rag_documents`
- `rag_chunks`

If PostgreSQL is not running, resolve the database service issue before continuing with startup.

## 3.3 Check WAHA

Check the Docker container:

```bash
docker ps --filter name=waha
```

Make sure the `waha` container has the status `Up`.

Check whether the API key is configured without displaying its value:

```bash
docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -q '^WAHA_API_KEY=' && echo "WAHA API KEY AVAILABLE" || echo "WAHA API KEY MISSING"
```

Load the API key into an environment variable:

```bash
export WAHA_API_KEY="$(docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^WAHA_API_KEY=' | cut -d= -f2-)"
```

Verify that the variable is available:

```bash
test -n "$WAHA_API_KEY" && echo "WAHA OK" || echo "WAHA MISSING"
```

Check the WAHA session:

```bash
curl -s -H "X-Api-Key: $WAHA_API_KEY" http://127.0.0.1:3000/api/sessions/test_chatbot
```

Make sure the `test_chatbot` session has the status:

```text
WORKING
```

The `default` session is not used by this chatbot configuration.

## 3.4 Check Hermes Agent

Check the Hermes Gateway status:

```bash
hermes gateway status
```

Make sure the gateway is running.

Check whether the API key is configured:

```bash
grep -q '^API_SERVER_KEY=' ~/.hermes/.env && echo "HERMES API KEY AVAILABLE" || echo "HERMES API KEY MISSING"
```

Load the API key into an environment variable:

```bash
export API_SERVER_KEY="$(grep '^API_SERVER_KEY=' ~/.hermes/.env | cut -d= -f2-)"
```

Check the Hermes API endpoint:

```bash
curl -s -o /dev/null -w "HTTP %{http_code}\n" \
-H "Authorization: Bearer $API_SERVER_KEY" \
http://127.0.0.1:8642/v1/models
```

Expected response:

```text
HTTP 200
```

If the endpoint returns HTTP 401, check the API key and Hermes authentication configuration.

## 3.5 Check the MCP server

List the MCP servers registered with Hermes:

```bash
hermes mcp list
```

Make sure the following MCP server is listed:

```text
rag_test
```

Test the MCP server:

```bash
hermes mcp test rag_test
```

Make sure the test succeeds.

Hermes launches and manages the MCP server. Do not run `server.py` manually when Hermes is already managing it.

## 3.6 Check the Bot Bridge project

Check the project directory:

```bash
ls -lah ~/rag_test
```

Make sure the following files and directory are available:

```text
rag_test/
├── bot.py
├── server.py
├── .venv/
└── AGENTS.md
```

Check the Python syntax:

```bash
cd ~/rag_test
source .venv/bin/activate
python -m py_compile bot.py server.py
```

If the command finishes without errors, the syntax of both Python files has been checked successfully.

---

# 4. Retrieval API Configuration

The Retrieval API runs on the laptop and connects to PostgreSQL on the VPS through an SSH tunnel.

## 4.1 Open the project directory

Open a new PowerShell terminal.

Navigate to the project directory:

```powershell
cd "C:\Users\dodih\OneDrive\Dokumen\Byme\bookabook-ingestion"
```

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Make sure the virtual environment is active.

## 4.2 Check the environment file

Make sure the `.env` file exists in the project root.

The required configuration is:

```env
GEMINI_API_KEY=your_gemini_api_key
DATABASE_URL=postgresql://user:password@127.0.0.1:5433/rag_test
GEMINI_MODEL=gemini-embedding-001
EMBEDDING_DIMENSION=768
```

Environment variable reference:

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Authenticates requests to Gemini for embedding generation |
| `DATABASE_URL` | Connects to PostgreSQL through local port 5433 |
| `GEMINI_MODEL` | Specifies the embedding model |
| `EMBEDDING_DIMENSION` | Sets the embedding dimension to 768 |

Use the credentials and API key that are already configured in your environment. Do not replace valid values with the placeholders shown above.

**Important:** Local port `5433` is available only while the PostgreSQL SSH tunnel is active.

---

# 5. Starting the System

After completing the checks, start the services in the order below.

The WhatsApp setup requires four active terminals. The web chat setup uses the common services plus a Hermes tunnel and the web API terminal.

## Terminal 1 — PostgreSQL SSH tunnel

**Location:** Laptop (PowerShell)

Open a new PowerShell terminal.

Run:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -L 5433:127.0.0.1:5432 ubuntu@43.157.227.92
```

Tunnel mapping:

```text
Laptop :5433  --->  VPS :5432
```

This tunnel allows the Retrieval API on the laptop to connect to PostgreSQL on the VPS.

After connecting, the terminal will open a VPS shell.

Keep this terminal open while the Retrieval API is in use.

## Terminal 2 — FastAPI Retrieval API

**Location:** Laptop (PowerShell)

Open a new PowerShell terminal.

Navigate to the project directory:

```powershell
cd "C:\Users\dodih\OneDrive\Dokumen\Byme\bookabook-ingestion"
```

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Start the Retrieval API:

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

When startup succeeds, Uvicorn should report that the application is running at:

```text
http://127.0.0.1:8000
```

Open the API documentation in a browser:

```text
http://127.0.0.1:8000/docs
```

Check the health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Make sure the API returns a healthy response.

Keep this terminal open.

## Terminal 3 — Reverse SSH tunnel

**Location:** Laptop (PowerShell)

Open a new PowerShell terminal.

Run:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" -o IdentitiesOnly=yes -R 8001:127.0.0.1:8000 ubuntu@43.157.227.92
```

Tunnel mapping:

```text
VPS :8001  --->  Laptop :8000
```

This tunnel allows the MCP server on the VPS to access the Retrieval API running on the laptop.

Make sure Terminal 2 is already running the Retrieval API before starting this tunnel.

Keep this terminal open.

## Terminal 4 — Bot Bridge

**Location:** VPS (Ubuntu)

Open a new PowerShell terminal on the laptop.

Connect to the VPS:

```powershell
ssh -i "$env:USERPROFILE\.ssh\rakspace_jihyoo" ubuntu@43.157.227.92
```

Navigate to the project directory:

```bash
cd ~/rag_test
```

Load the WAHA API key:

```bash
export WAHA_API_KEY="$(docker inspect waha --format '{{range .Config.Env}}{{println .}}{{end}}' | grep '^WAHA_API_KEY=' | cut -d= -f2-)"
```

Load the Hermes API key:

```bash
export API_SERVER_KEY="$(grep '^API_SERVER_KEY=' ~/.hermes/.env | cut -d= -f2-)"
```

Verify both environment variables:

```bash
test -n "$WAHA_API_KEY" && echo "WAHA OK" || echo "WAHA MISSING"
test -n "$API_SERVER_KEY" && echo "HERMES OK" || echo "HERMES MISSING"
```

Both checks should return:

```text
WAHA OK
HERMES OK
```

Activate the virtual environment:

```bash
source .venv/bin/activate
```

Start the Bot Bridge:

```bash
uvicorn bot:app --host 0.0.0.0 --port 8765
```

A successful startup should display:

```text
Application startup complete.
```

The Bot Bridge is now ready to receive webhooks from WAHA.

Keep this terminal open.

---

# 6. Verifying Component Connectivity

After the required terminals are active, verify connectivity between the components.

## 6.1 Check the Retrieval API from the VPS

Open a new VPS terminal or use another VPS shell session.

Run:

```bash
curl -s http://127.0.0.1:8001/health
```

This endpoint checks connectivity from the VPS to the Retrieval API through the reverse SSH tunnel.

Expected response:

```json
{
  "status": "ok",
  "api": "ok",
  "database": "connected"
}
```

Make sure the database status is `connected`.

## 6.2 Check the WAHA session

On the VPS, run:

```bash
curl -s -H "X-Api-Key: $WAHA_API_KEY" http://127.0.0.1:3000/api/sessions/test_chatbot
```

Make sure the session status is `WORKING`.

## 6.3 Check the Hermes API

On the VPS, run:

```bash
curl -s -o /dev/null -w "HTTP %{http_code}\n" \
-H "Authorization: Bearer $API_SERVER_KEY" \
http://127.0.0.1:8642/v1/models
```

Expected response:

```text
HTTP 200
```

## 6.4 Check MCP

On the VPS, run:

```bash
hermes mcp test rag_test
```

Make sure the MCP test succeeds.

---

# 7. Testing the WhatsApp Chatbot

After all services are running and connectivity checks have passed:

1. Make sure the WAHA session `test_chatbot` has the status `WORKING`.
2. Make sure the Bot Bridge displays `Application startup complete`.
3. Send a message from WhatsApp to the chatbot number.
4. Verify that the WAHA webhook reaches the Bot Bridge.
5. Verify that the typing indicator appears.
6. Verify that Hermes processes the message.
7. Verify that Hermes uses the `bookabook_search` MCP tool when a question requires information from the knowledge base.
8. Verify that the response is delivered back to WhatsApp.

Example test:

```text
User:
What is Book By Me?

Chatbot:
Provides an explanation based on the information available
in the Bookabook knowledge base.
```

Check the Bot Bridge logs.

A successfully handled webhook may produce a log entry similar to:

```text
POST /webhook HTTP/1.1 200 OK
```

HTTP 200 indicates that the application handled the webhook request. Also verify that the reply is actually delivered to WhatsApp.

---

# 8. Troubleshooting

| Issue | Possible cause | What to check |
| --- | --- | --- |
| PostgreSQL is not running | Database service is stopped | `sudo systemctl status postgresql` |
| Database not found | Incorrect database name or configuration | `sudo -u postgres psql -l` |
| pgvector is unavailable | Extension is not enabled | Check `pg_extension` |
| WAHA container is stopped | Docker container is not running | `docker ps -a --filter name=waha` |
| WAHA returns HTTP 401 | API key is missing or incorrect | Reload `WAHA_API_KEY` |
| WAHA session is not `WORKING` | WhatsApp session is disconnected | Check the `test_chatbot` session |
| Hermes returns HTTP 401 | API key is incorrect | Check `API_SERVER_KEY` |
| MCP test fails | Configuration or Retrieval API connectivity issue | `hermes mcp test rag_test` |
| Retrieval API is unreachable | FastAPI is not running | Check Terminal 2 |
| Database is disconnected | PostgreSQL tunnel is inactive | Check Terminal 1 |
| VPS cannot access port 8001 | Reverse SSH tunnel is inactive | Check Terminal 3 |
| Webhook returns HTTP 500 | An error occurred in the Bot Bridge | Check the traceback in Terminal 4 |
| Webhook returns HTTP 200 but no reply arrives | Message delivery or Hermes processing issue | Check Bot Bridge and Hermes logs |
| Gemini API error | API key or quota issue | Check the Gemini configuration |

## 8.1 Check listening ports

To inspect listening ports on the VPS:

```bash
sudo ss -lntp
```

To check the Bot Bridge process:

```bash
pgrep -af "uvicorn bot:app"
```

Do not start a second Bot Bridge process if port `8765` is already in use.

## 8.2 If the Bot Bridge encounters an error

Inspect the error output in the terminal running:

```bash
uvicorn bot:app --host 0.0.0.0 --port 8765
```

Review the Python traceback displayed before the HTTP 500 response.

Do not rely on the HTTP status alone; it does not explain the underlying cause.

---

# 9. Operational Notes

1. PostgreSQL, WAHA, and Hermes Agent run on the VPS.
2. Hermes manages the MCP server.
3. The Bot Bridge runs on the VPS and connects WAHA to the Hermes API.
4. The FastAPI Retrieval API runs on the laptop.
5. The laptop must remain powered on and connected to the internet while the Retrieval API is in use.
6. The PostgreSQL SSH tunnel and reverse SSH tunnel must remain active while the system is running.
7. Environment variables set with `export` apply only to that terminal session and its child processes.
8. If the Bot Bridge terminal is closed, reload the required environment variables before starting the application again.
9. Do not run two Bot Bridge processes on the same port.
10. Never share `.env` files, API keys, database passwords, or private SSH keys.

---

# 10. Short Startup Sequence

When all services are already installed and configured, use the following sequence to start the WhatsApp channel:

| Order | Terminal | Component | Expected status |
| ---: | --- | --- | --- |
| 1 | Laptop — PowerShell | PostgreSQL SSH tunnel | SSH connection established |
| 2 | Laptop — PowerShell | FastAPI Retrieval API | API running on port 8000 |
| 3 | Laptop — PowerShell | Reverse SSH tunnel | VPS port 8001 forwards to the laptop |
| 4 | VPS — Ubuntu | Bot Bridge | `Application startup complete` |

Before following this sequence, make sure PostgreSQL, WAHA, Hermes Gateway, and MCP are already running on the VPS.

**The WhatsApp system is ready when:**

- PostgreSQL is accessible.
- The WAHA session `test_chatbot` has the status `WORKING`.
- The Hermes API responds with HTTP 200.
- The `rag_test` MCP server passes its test.
- The Retrieval API is accessible from the VPS.
- The Bot Bridge starts successfully.
- The chatbot can receive and send WhatsApp messages.

---

# 11. Bookabook AI Support Web Chat

The web chat is a separate channel from WAHA and the Bot Bridge. The browser communicates only with the FastAPI proxy on the same origin. The proxy forwards conversations to Hermes Agent using the `hermes-agent` model, SSE streaming, and the same service system prompt used by the Bot Bridge. Hermes continues to use the MCP server and knowledge base configured in the gateway.

## Web-related project structure

```text
api.py                 # Existing Retrieval API
bot.py                 # Existing WAHA / WhatsApp Bot Bridge
web_api.py              # Hermes proxy and static web server
src/retrieval.py        # Existing retrieval implementation
web/
├── index.html
├── css/style.css
└── js/app.js
```

## Configuration and installation

Make sure the project `.env` file (which should be listed in `.gitignore`) contains the following backend configuration. Do not put the API key in frontend files or share the `.env` file.

```ini
HERMES_API_URL=http://127.0.0.1:8642/v1/chat/completions
HERMES_API_KEY=your_hermes_api_key
```

Start the SSH tunnel that forwards the Hermes gateway to local port `8642`. Then, from the project root, run:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The `HERMES_API_KEY` used by this project is separate from the `API_SERVER_KEY` environment variable used by the Bot Bridge. Set `HERMES_API_KEY` to the appropriate Hermes credential. The web proxy does not use the WAHA key.

## Run and open the web chat

```powershell
python -m uvicorn web_api:app --host 127.0.0.1 --port 8760
```

Open `http://127.0.0.1:8760/` in a browser. The UI supports starting a new conversation, pressing Enter to send a message, using Shift+Enter for a new line, and displaying response chunks as they stream. A separate frontend server is not required.

## Web endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Checks the proxy configuration and Hermes availability through `/v1/models`. |
| `POST` | `/api/chat` | Forwards the chat history to Hermes and returns an SSE stream. |

The `/api/chat` request body contains a list of messages using the `role` and `content` fields:

```json
{
  "messages": [
    {"role": "user", "content": "What is the ByMe program?"}
  ]
}
```

## Manual testing

With the tunnel and proxy running, check the health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8760/api/health
```

Send a question and inspect the SSE stream:

```powershell
curl.exe -N -X POST http://127.0.0.1:8760/api/chat `
  -H "Content-Type: application/json" `
  -H "Accept: text/event-stream" `
  -d '{"messages":[{"role":"user","content":"What is the ByMe program?"}]}'
```

The backend does not log the API key and returns a safe configuration message if the key is missing. The browser does not receive or store the Hermes credential. Proxy logs are written to `logs/web_api.log`.
