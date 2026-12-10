# Enterprise RAG Agent

A document-grounded question-answering API built with FastAPI, OpenAI models, ChromaDB, and the Model Context Protocol (MCP).

Upload PDF, Markdown, or plain-text documents, index their contents, and ask questions against the resulting knowledge base. Answers include the retrieved source passages used to generate them.

## Features

- PDF, Markdown, and plain-text ingestion
- Configurable text chunking with overlap
- OpenAI embeddings and chat completion
- Persistent ChromaDB vector storage
- Semantic retrieval with configurable result count
- Answers grounded in retrieved document excerpts
- Source references returned with each answer
- FastAPI endpoints and interactive API documentation
- MCP tool for searching the knowledge base
- Docker support

## Requirements

- Python 3.11+
- OpenAI API key
- Docker (optional)

## Run locally

Clone the repository:

```bash
git clone https://github.com/truly-vivek/enterprise-rag-agent.git
cd enterprise-rag-agent
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set `OPENAI_API_KEY`. Keep the real `.env` file private and out of version control.

Start the API:

```bash
uvicorn app.main:app --reload
```

The service runs at http://localhost:8000. Interactive API documentation is available at http://localhost:8000/docs.

## API endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Service health |
| POST | `/documents` | Upload and index a PDF, TXT, or MD file |
| GET | `/documents` | List indexed documents and chunk counts |
| POST | `/query` | Ask a question against indexed documents |

### Upload a document

```bash
curl -X POST "http://localhost:8000/documents" \
  -F "file=@employee-handbook.pdf"
```

### Ask a question

```bash
curl -X POST "http://localhost:8000/query" \
  -H "Content-Type: application/json" \
  -d '{"question":"What is the annual leave policy?","top_k":5}'
```

The response includes an answer and a list of source records. Each source identifies the document, chunk ID, retrieved text, and vector distance.

## MCP server

The project exposes a `search_knowledge_base` MCP tool. Run it using:

```bash
python -m app.mcp_server
```

Configure an MCP-compatible client to launch this command from the repository directory. The server uses the same environment variables and persistent vector store as the API.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | — | API key for embeddings and chat |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | Chat model |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model |
| `CHROMA_PERSIST_DIRECTORY` | `./data/chroma` | Vector database location |
| `CHROMA_COLLECTION` | `knowledge_base` | Collection name |
| `MAX_UPLOAD_MB` | `20` | Maximum upload size |
| `CHUNK_SIZE` | `1000` | Chunk size in characters |
| `CHUNK_OVERLAP` | `150` | Overlap between chunks |
| `TOP_K` | `5` | Default retrieval count |

## Docker

Create a local `.env` file, then run:

```bash
docker compose up --build
```

The `data` directory is mounted to persist the vector database between restarts.

## Tests

Install the dependencies and run:

```bash
pytest
```

## Production considerations

This repository provides a working development foundation. Before handling confidential business data or exposing the service publicly, add authentication, authorisation, tenant isolation, upload scanning, rate limiting, audit logging, secrets management, retention policies, and TLS. Review the data handling terms of the model and hosting providers before processing sensitive information.

## License

See [LICENSE](LICENSE).



## Enterprise operations agent

The API also exposes an operations-agent workflow under `/operations`. It demonstrates customer lookup, order retrieval, durable run history, and human-approved follow-up task creation.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/operations/agent/execute` | Plan and execute a read-only customer lookup or propose a follow-up |
| POST | `/operations/agent/runs/{run_id}/approval` | Approve or reject a proposed follow-up task |
| GET | `/operations/agent/runs` | List recent agent runs |
| GET | `/operations/tasks` | List created follow-up tasks |

A synthetic customer (`CUST-1001`, Northstar Labs) and order are seeded automatically for local demonstration. Use synthetic data only.

### Example: retrieve customer information

```bash
curl -X POST http://localhost:8000/operations/agent/execute \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":"CUST-1001","request":"Show this customer account and latest order"}'
```

### Example: propose a follow-up

```bash
curl -X POST http://localhost:8000/operations/agent/execute \
  -H 'Content-Type: application/json' \
  -d '{"customer_id":"CUST-1001","request":"Create a follow-up task to call the customer tomorrow"}'
```

The response contains a `run_id` and `awaiting_approval` status. No task is created until a human approves it:

```bash
curl -X POST http://localhost:8000/operations/agent/runs/RUN_ID/approval \
  -H 'Content-Type: application/json' \
  -d '{"approved":true}'
```

When `OPENAI_API_KEY` is configured, the planner uses OpenAI function calling to select a read-only lookup or an approval-gated follow-up proposal. Without a key, deterministic demo mode keeps the workflow testable locally; the API response identifies the planner mode. Demo mode is not an LLM inference result.

Set `OPS_DB_PATH` to change the SQLite database location. The default is `./data/operations.db`.

### Safety and production considerations

- Mutating follow-up actions are approval-gated; the model cannot directly create tasks.
- The sample data is synthetic and must not be replaced with real customer data in a public demo.
- Before production use, add authentication, tenant isolation, role-based approval permissions, audit retention, rate limiting, database migrations, secret management, and request idempotency.
