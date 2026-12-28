# Customer Service AI Support

## Project Overview

Customer Service AI Support is an AI-powered customer service chatbot built around a Retrieval-Augmented Generation (RAG) architecture. It provides two conversational channels—WhatsApp and a browser-based web chat—using a shared AI agent and knowledge base.

The system retrieves relevant information from curated website content before generating an answer. This helps the assistant provide responses grounded in available source material rather than relying only on the language model's general knowledge.

## System Architecture

![Customer Service AI Support Architecture](./arch.png)

The system is divided between a cloud VPS and a local development machine:

- **VPS (Cloud Server):** Hosts the WhatsApp gateway, Bot Bridge, Hermes Agent, and MCP server.
- **Laptop (Local):** Runs the FastAPI Retrieval API and connects to PostgreSQL through an SSH tunnel.

### Communication Channels

| Channel | Request flow | Purpose |
| --- | --- | --- |
| WhatsApp | User → WAHA → Bot Bridge → Hermes Agent → MCP Server → Retrieval API → PostgreSQL | Handles incoming and outgoing WhatsApp conversations. |
| Web Chat | User → Web API (`web_api.py`) → Hermes Agent → MCP Server → Retrieval API → PostgreSQL | Provides a browser-based chat interface with streamed responses. |

The web chat is an independent channel. It does not depend on WAHA or the WhatsApp Bot Bridge. Both channels use the same Hermes Agent, MCP integration, and knowledge base.

### Core Components

| Component | Technology | Responsibility |
| --- | --- | --- |
| WhatsApp Gateway | WAHA | Receives and sends WhatsApp messages. |
| Bot Bridge | Python, FastAPI | Connects WAHA webhooks with the Hermes Agent API. |
| Web Chat Backend | Python, FastAPI | Serves the web interface and securely proxies chat requests to Hermes. |
| AI Agent | Hermes Agent | Manages conversations, determines when retrieval is needed, and generates responses. |
| Tool Integration | Model Context Protocol (MCP) | Exposes the knowledge-search capability to the AI Agent. |
| Retrieval API | Python, FastAPI | Performs hybrid retrieval over the knowledge base. |
| Database | PostgreSQL, pgvector | Stores source documents, text chunks, and vector embeddings. |
| Embedding Model | Gemini `gemini-embedding-001` | Generates vector representations for document chunks and search queries. |

## Knowledge Base and RAG Pipeline

The knowledge base currently contains scraped and curated Markdown content from:

- Bookabook
- Kelas Karya
- Karya Raya

The ingestion pipeline processes Markdown files and stores searchable content in PostgreSQL with pgvector.

### Ingestion Flow

1. Discover Markdown documents in the configured source directories.
2. Read document content and metadata.
3. Split the content into smaller text chunks.
4. Generate embeddings using Gemini `gemini-embedding-001`.
5. Store document metadata, chunks, and embeddings in PostgreSQL.
6. Skip documents whose content has not changed, using content-hash checks.

### Retrieval Flow

1. Hermes Agent determines that a question requires knowledge-base information.
2. Hermes calls the MCP knowledge-search tool.
3. The MCP server forwards the query to the Retrieval API.
4. The Retrieval API performs hybrid search using vector similarity and PostgreSQL full-text search.
5. Relevant chunks are returned to Hermes as context.
6. Hermes generates a response based on the retrieved information.

## Technology Stack

- **Languages:** Python, JavaScript, HTML, CSS
- **Backend:** FastAPI, Uvicorn
- **AI Agent:** Hermes Agent
- **Tool Integration:** Model Context Protocol (MCP)
- **Database:** PostgreSQL, pgvector
- **Embeddings:** Gemini `gemini-embedding-001` (768 dimensions)
- **Messaging:** WAHA
- **Web Interface:** HTML, CSS, JavaScript with server-sent event (SSE) streaming
- **Connectivity:** SSH tunnels between the local environment and VPS
The VPS-side integration is maintained separately and includes the MCP server, WhatsApp Bot Bridge, and agent instructions.

## Design Notes

- WhatsApp and web chat are separate entry points, not separate AI systems.
- Both channels share the same agent and knowledge retrieval layer.
- The browser never receives the Hermes API credential; requests are proxied through the web backend.
- The Retrieval API and database are connected through SSH tunneling in the current development setup.
- The ingestion process is incremental: unchanged documents are skipped, while new or modified documents are processed.
- The architecture allows additional knowledge sources and communication channels to be integrated without replacing the core RAG pipeline.
