# Flexible GraphRAG

Flexible GraphRAG is an open source AI context platform supporting a document processing pipeline (Docling, LlamaParse, or LiteParse), knowledge graph auto-building, ontologies, schemas, many LLM providers, GraphRAG and RAG, hybrid semantic search (fulltext, vector, property graph, RDF/SPARQL), AI query, and AI chat. The backend is Python with LlamaIndex and LangChain as peer frameworks. LlamaIndex is the default for each pipeline stage; LangChain can be selected per stage in environment configuration. The API is a REST FastAPI service. Angular, React, and Vue TypeScript frontends and an MCP server are included. The stack supports 14 data sources: 10 with incremental auto-sync (Alfresco, Nuxeo, SharePoint, OneDrive, Box, Google Drive, Amazon S3, Google Cloud Storage, Azure Blob Storage, Filesystem) and 4 without (CMIS, Web Pages, Wikipedia, YouTube); 15 property graph databases, 4 RDF triple stores (Apache Jena Fuseki, Ontotext GraphDB, Oxigraph, Amazon Neptune RDF), 10 vector databases, OpenSearch / Elasticsearch / BM25 search, Alfresco, and Nuxeo. With per-user sign-in, search and AI answers use only the documents each user may read. Databases and dashboards can be enabled with the provided Docker Compose layout. Optionally, the ingest pipeline, hybrid search, and AI query can run through customizable **Langflow** visual flows (12 custom Langflow components). As a further option, ingest can run on a **CocoIndex** (Rust engine) pipeline (`PIPELINE_BACKEND=cocoindex`) that reuses the same sources, targets, parsers and KG extractors, adding step-level memoization, automatic delete reconciliation, custom KG extractors, and entity resolution. A meeting-notes example is included. And optionally, **[Hyland OpenArch](https://github.com/Hyland/OpenArch)**, an AI-ready content repository for documents with their extracted text and vector embeddings, can be the search + vector store and the store for data sources and document state.

**New in 0.12.0:** this MCP server can be installed on Python 3.15; no changes to its tools. New in backend 0.12.0: **Python 3.15** is supported, with free-threaded 3.15t as a developer preview (Chroma is not available on 3.15) (see [Python 3.15](https://stevereiner.github.io/flexible-graphrag/ADVANCED/PYTHON-3.15/)); **security fixes**: names taken from documents are cleaned once for every graph store, plus fixes in the RDF, Neptune, ArcadeDB, NebulaGraph and Gremlin / Cosmos DB adapters, in the read-only check on graph Q&A, and in the temp file names of content sources; **timeouts** so a stalled LLM call or graph question no longer hangs a search (`<PROVIDER>_TIMEOUT`, `GRAPH_QA_TIMEOUT`); the Docker UI containers also work on their own ports; and fixes for Neptune, Gremlin / Cosmos DB, NebulaGraph, ArcadeDB, Ladybug and OpenArch. Entity and relationship types with punctuation get a new name (`R&D` becomes `R_D`) when their documents are ingested again.

**New in 0.11.0:** no changes to this MCP server's tools. New in backend 0.11.0: an early version of a **Desktop App** (Tauri/Rust) around the React, Vue or Angular UI with the 5 Flexible GraphRAG tabs, that adds browsing, ingesting, searching and graph viewing (5th tab) of **local files and folders (can auto-sync)** along with all the other data sources; in the desktop and web UIs, **Browse...** shows a file/folder browser in the **Alfresco, Nuxeo, CMIS, SharePoint, OneDrive, Box, S3, Azure Blob, GCS, Google Drive** data source forms; an optional lighter Docker-free config (e.g. for the desktop app): **SQLite** as the auto-sync incremental update state store (`INCREMENTAL_STATE_STORE=sqlite`) along with embedded stores such as LanceDB, BM25, LadybugDB; **Federated Flexible GraphRAG Backends**: search and AI query/chat (including this MCP server's `query_documents` and `search_documents`) that fuse results e.g. from a personal backend, plus a team one, plus a company one (`REMOTE_FG_BACKENDS`). See the [docs](https://stevereiner.github.io/flexible-graphrag/).

**New in 0.10.0:** no changes to this MCP server's tools. New in backend 0.10.0: a Graph tab in the UIs, and an Ollama fix that keeps models on the GPU (new `OLLAMA_CONTEXT_WINDOW`, default 8192) (see [Ollama configuration](https://stevereiner.github.io/flexible-graphrag/LLM/OLLAMA-CONFIGURATION/)).

**New in 0.9.1:** for this MCP server, `ingest_documents` with the filesystem source only accepts paths under the backend's `uploads/`, `SOURCE_PATHS` or `INGEST_ALLOWED_PATHS` (set in the backend's `.env`); other paths get a 400. New in backend 0.9.1: OpenArch in the Docker Compose stack; faster KG extraction by raising `KG_EXTRACTION_WORKERS` (default 4; 8-16 with cloud LLMs); security fixes (see [SECURITY.md](https://github.com/stevereiner/flexible-graphrag/blob/main/SECURITY.md)): query injection fixed in several graph adapters and the RDF converter, and graph Q&A behind the query tools runs only read queries. Also preparatory work for Python 3.15 (see [Python 3.15](https://stevereiner.github.io/flexible-graphrag/ADVANCED/PYTHON-3.15/)).

**New in 0.9.0:** optional [Hyland OpenArch](https://github.com/Hyland/OpenArch) as the backend's search + vector store and as the store for data sources and document state, with no PostgreSQL (see [usage](https://stevereiner.github.io/flexible-graphrag/DATABASES/OPENARCH/OPENARCH/)); the ingest tools (`ingest_documents`, `ingest_text`, `test_with_sample`) take `enabled_graph` / `enabled_rdf` to choose the property graph and the RDF graph separately.

This package is the MCP server — it connects to the Flexible GraphRAG FastAPI backend (status, ingest, hybrid search, AI Q&A) for Claude Desktop and other MCP clients.

- **Repository**: [github.com/stevereiner/flexible-graphrag](https://github.com/stevereiner/flexible-graphrag)
- **Full README**: [README.md on GitHub](https://github.com/stevereiner/flexible-graphrag/blob/main/README.md)
- **Documentation**: [stevereiner.github.io/flexible-graphrag](https://stevereiner.github.io/flexible-graphrag/)

---

# Flexible GraphRAG MCP Server

Model Context Protocol (MCP) server for Flexible GraphRAG: connects to the FastAPI backend (status, ingest, hybrid search, AI Q&A). Same project scope as the main stack — **LlamaIndex** / **LangChain** peer frameworks, 14 data sources, 15 property graph databases, 4 RDF stores, vector databases, and search engines.

- **Repository**: [github.com/stevereiner/flexible-graphrag](https://github.com/stevereiner/flexible-graphrag)
- **Full README**: [README.md on GitHub](https://github.com/stevereiner/flexible-graphrag/blob/main/README.md)
- **Documentation**: [stevereiner.github.io/flexible-graphrag](https://stevereiner.github.io/flexible-graphrag/)

## Quick Start

### 1. Choose Your Platform & Method

| Platform | Recommended | Alternative | Why |
|----------|-------------|-------------|-----|
| **Windows** | `pipx` | `uvx` | Clean system install vs. no install needed |
| **macOS** | `pipx` | `uvx` | Clean system install vs. no install needed |

### 2. Install

#### pipx (Recommended)
```bash
cd flexible-graphrag-mcp
pipx install .
```

#### uvx (No installation)
```bash
# Auto-installs when first used
uvx flexible-graphrag-mcp
```

### 3. Configure Claude Desktop

Copy the appropriate config file to your Claude Desktop configuration:

#### Windows
- **Config location**: `%APPDATA%\Claude\claude_desktop_config.json`
- **pipx**: Use `claude-desktop-configs/windows/pipx-config.json`
- **uvx**: Use `claude-desktop-configs/windows/uvx-config.json`

#### macOS
- **Config location**: `~/Library/Application Support/Claude/claude_desktop_config.json`
- **pipx**: Use `claude-desktop-configs/macos/pipx-config.json`
- **uvx**: Use `claude-desktop-configs/macos/uvx-config.json`

### 4. Test Installation

Restart Claude Desktop and test:
```
@flexible-graphrag Check system status
```

## Configuration Files

### Claude Desktop Configs

```
claude-desktop-configs/
├── windows/
│   ├── pipx-config.json    # Windows + pipx
│   └── uvx-config.json     # Windows + uvx
└── macos/
    ├── pipx-config.json    # macOS + pipx
    └── uvx-config.json     # macOS + uvx

mcp-inspector/
├── pipx-stdio-config.json  # MCP Inspector + pipx (stdio - try first)
├── pipx-http-config.json   # MCP Inspector + pipx (HTTP - fallback)
├── uvx-stdio-config.json   # MCP Inspector + uvx (stdio - try first)
└── uvx-http-config.json    # MCP Inspector + uvx (HTTP - fallback)
```

### Key Differences

#### Windows Configs
- Include Unicode environment variables (`PYTHONIOENCODING`, `PYTHONLEGACYWINDOWSSTDIO`)
- Prevent Unicode encoding errors with emojis and special characters

#### macOS Configs  
- Clean and simple - no special environment variables needed
- Standard MCP protocol over stdio

#### MCP Inspector Configs
- **stdio configs**: Standard MCP protocol - try these first
- **http configs**: HTTP transport fallback if stdio has issues (like proxy problems)
- HTTP mode runs on port 3001 by default (configurable with `--port` argument)
- Platform-independent - works on Windows, macOS, and Linux

## Installation Methods

### pipx (Recommended)

**Advantages:**
- ✅ Clean system-level installation
- ✅ Isolated dependencies
- ✅ Simple `flexible-graphrag-mcp` command
- ✅ Automatic PATH management

**Installation:**
```bash
cd flexible-graphrag-mcp
pipx install .
```

**Update:**
```bash
pipx reinstall flexible-graphrag-mcp
```

### uvx (Alternative)

**Advantages:**
- ✅ No installation required
- ✅ Automatic dependency management
- ✅ Always runs latest version
- ✅ Great for testing

**Usage:**
```bash
uvx flexible-graphrag-mcp
```

## Prerequisites

### Backend Server Required
The MCP server communicates with the FastAPI backend, so you must have it running:

```bash
cd flexible-graphrag
uv run uvicorn main:app --host 0.0.0.0 --port 8000
```

### Environment Configuration
Ensure your `.env` file is properly configured in the main project directory:

```env
# Neo4j Configuration
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your-password
NEO4J_DATABASE=neo4j

# LLM Configuration
OPENAI_API_KEY=your-key
LLM_PROVIDER=openai
EMBEDDING_PROVIDER=openai
```

## HTTP Mode for MCP Inspector

For debugging with MCP Inspector, the server supports HTTP transport:

```bash
# Using pipx
flexible-graphrag-mcp --http --port 3001

# Using uvx  
uvx flexible-graphrag-mcp --http --port 3001

# Custom port
flexible-graphrag-mcp --http --port 8080
```

The `mcp-inspector/*-http-config.json` files connect to a server started this way, at `http://localhost:3001/mcp` (streamable HTTP; change the URL for another port). HTTP mode works better than stdio for debugging complex MCP interactions. The `*-stdio-config.json` files start the server themselves, with `PYTHONIOENCODING=utf-8` as the Claude Desktop configs do.

## Securing the MCP transport (OAuth2 bearer)

You can require **callers of this MCP server** to present an OAuth2 bearer token, validated against an
OIDC IdP's JWKS (e.g. Keycloak). This uses FastMCP's JWT verifier and applies to the **HTTP** transport
only (stdio ignores it). It's separate from the data-source credentials passed through in
`alfresco_config` / `nuxeo_config`.

```bash
# Require a valid bearer token on the HTTP endpoint
MCP_TRANSPORT_AUTH=true \
MCP_AUTH_JWKS_URI=http://host.docker.internal:8091/realms/alfresco/protocol/openid-connect/certs \
flexible-graphrag-mcp --http --port 3001
```

RS256 tokens are validated against the JWKS, so only genuine IdP-signed tokens are accepted:

- no token → `401`
- `Authorization: Bearer <valid-token>` → `200`

**MCP Inspector:** set the server URL to `http://localhost:3001/mcp` and add an
`Authorization: Bearer <token>` header (obtain the token out-of-band from your IdP; the server validates
but does not issue tokens).

Env vars: `MCP_TRANSPORT_AUTH` (default `false`), `MCP_AUTH_JWKS_URI`, `MCP_AUTH_ISSUER` (optional — the
MCP SDK requires an **HTTPS** issuer, so leave unset for a local http Keycloak; the JWKS signature check
still gates access), `MCP_AUTH_AUDIENCE` (optional).

## Permission filtering: three levels

Search and query through the MCP server can answer from everything, or only from what a given user
may read ([Sign-In guide](https://stevereiner.github.io/flexible-graphrag/DATA-SOURCES/SIGN-IN-GUIDE/)):

| Level | How | Result |
| --- | --- | --- |
| **1** (default) | `search_documents` / `query_documents` with no credentials | No filtering: every document in the stores |
| **2** | the same tools with `source_auth` (or `alfresco_ticket`), e.g. from `sign_in` | The sources you pass credentials for are filtered to what that user may read; the others stay unfiltered |
| **3** | `MCP_BROWSER_SIGN_IN=true` | Also the `start_sign_in` / `finish_sign_in` tools: sign in to Microsoft 365, Box, Google or Azure Storage in your browser, then pass the credential as in level 2 |

**Level 1 needs the backend to trust this server**, because by default the backend leaves out a
governed source's documents from a question that brings no sign-in (`SOURCE_QUERY_AUTH=required`).
Set the same random value on both sides:

- backend `.env`: `TRUSTED_CLIENT_KEY=<random>`
- MCP server env (e.g. the `env` block of its Claude Desktop config): `FLEXIBLE_GRAPHRAG_TRUSTED_KEY=<random>`

Keep the key secret: anything that sends it gets unfiltered answers. Without it, the backend's own
`SOURCE_QUERY_AUTH` rules apply to MCP questions as to any other caller.

`sign_in` (username / password for `alfresco`, `nuxeo`, `cmis`; the IAM access key for `s3`) is
always available. At level 3, `start_sign_in(source)` returns a link to open in your browser; after
signing in, tell the assistant, and `finish_sign_in(handoff_id)` collects the credential (it returns
at once; `wait_seconds` makes it wait). `AUTH_HANDOFF_CONFIRM_CODE=true` on the backend adds a code
to compare first, for a shared backend.

### Backend with an API token

If the backend has an `API_TOKEN` (optional, off by default; v0.11.0+), set
`FLEXIBLE_GRAPHRAG_API_TOKEN` to the same value in the MCP server env; it is sent as `X-API-Token`.
See [API Token and CORS](https://stevereiner.github.io/flexible-graphrag/CONFIGURATION/API-TOKEN-CORS/).

## Available Tools

- **`get_system_status()`** - System status and configuration
- **`ingest_documents()`** - Ingest documents from 14 data sources (all support `skip_graph`; filesystem/Alfresco/CMIS use `paths`; Alfresco also supports `nodeDetails` list)
- **`ingest_text(content, source_name)`** - Ingest custom text content
- **`search_documents(query, top_k, source_auth, sources)`** - Hybrid search for document retrieval
- **`query_documents(query, top_k, source_auth, sources)`** - AI-generated answers from documents
- **`list_sources()`** - The sources in the stores, for `sources`
- **`get_auth_requirements()`** - Which sign-ins the stored content needs
- **`sign_in(source, username, password, url)`** - Alfresco, Nuxeo, CMIS sign-in, or S3 with an IAM access key
- **`start_sign_in(source)`** / **`finish_sign_in(handoff_id)`** - Microsoft 365, Box, Google or Azure Storage sign-in in a browser (only with `MCP_BROWSER_SIGN_IN=true`)
- **`test_with_sample()`** - Quick test with sample text
- **`check_processing_status(processing_id)`** - Check async operation status
- **`get_python_info()`** - Python environment information
- **`health_check()`** - Backend connectivity check

## Tool Details

### `ingest_documents`
Ingest documents from various sources into the knowledge graph.

**Parameters:**
- `data_source` (string, default: "filesystem"): Type of data source
  - Options: `filesystem`, `cmis`, `alfresco`, `web`, `wikipedia`, `youtube`, `s3`, `gcs`, `azure_blob`, `onedrive`, `sharepoint`, `box`, `google_drive`
- `paths` (string, optional): File path(s) to process (for filesystem, Alfresco, and CMIS sources)
  - Single path: `"/path/to/file.pdf"`
  - Multiple paths (JSON array): `["file1.pdf", "file2.docx"]`
- `skip_graph` (boolean, default: false): Skip knowledge graph extraction on a per-ingest basis for faster performance (vector + search only)
- `enabled_graph` / `enabled_rdf` (boolean, optional): Build only the property graph or only the RDF graph; one left out follows the server's `DEFAULT_ENABLED_GRAPH` / `DEFAULT_ENABLED_RDF` (both true unless set)
- `cmis_config` (string, optional): CMIS configuration as JSON string
- `alfresco_config` (string, optional): Alfresco configuration as JSON string (also supports `nodeDetails` list for multi-select)
- `web_config` (string, optional): Web page configuration as JSON string
- `wikipedia_config` (string, optional): Wikipedia configuration as JSON string
- `youtube_config` (string, optional): YouTube configuration as JSON string
- `s3_config` (string, optional): Amazon S3 configuration as JSON string
- `gcs_config` (string, optional): Google Cloud Storage configuration as JSON string
- `azure_blob_config` (string, optional): Azure Blob Storage configuration as JSON string
- `onedrive_config` (string, optional): Microsoft OneDrive configuration as JSON string
- `sharepoint_config` (string, optional): Microsoft SharePoint configuration as JSON string
- `box_config` (string, optional): Box configuration as JSON string
- `google_drive_config` (string, optional): Google Drive configuration as JSON string

**Example - Basic filesystem with skip_graph:**
```json
{
  "data_source": "filesystem",
  "paths": "[\"./sample-docs/cmispress.txt\", \"./sample-docs/space-station.txt\"]",
  "skip_graph": true
}
```

**Example - CMIS with single path:**
```json
{
  "data_source": "cmis",
  "paths": "[\"/Shared/GraphRAG/cmispress.txt\"]",
  "cmis_config": "{\"url\": \"https://cmis.example.com\", \"username\": \"admin\", \"password\": \"password\", \"folder_path\": \"/Shared/GraphRAG\"}"
}
```

**Example - Alfresco with single path:**
```json
{
  "data_source": "alfresco",
  "paths": "[\"/Shared/GraphRAG/space-station.txt\"]",
  "alfresco_config": "{\"url\": \"https://alfresco.example.com\", \"username\": \"admin\", \"password\": \"password\", \"path\": \"/Shared/GraphRAG\"}"
}
```

**Example - Alfresco with nodeDetails (multi-select from ACA):**
```json
{
  "data_source": "alfresco",
  "alfresco_config": "{\"url\": \"https://alfresco.example.com\", \"username\": \"admin\", \"password\": \"password\", \"nodeDetails\": [{\"id\": \"abc123\", \"name\": \"doc1.pdf\", \"path\": \"/Shared/GraphRAG/doc1.pdf\", \"isFile\": true, \"isFolder\": false}], \"recursive\": false}"
}
```

**Example - Amazon S3:**
```json
{
  "data_source": "s3",
  "s3_config": "{\"bucket_name\": \"my-bucket\", \"prefix\": \"documents/\", \"access_key\": \"AKIAIOSFODNN7EXAMPLE\", \"secret_key\": \"wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY\", \"region_name\": \"us-east-1\"}"
}
```

## Example Usage

### Basic Document Ingestion
```
@flexible-graphrag Please ingest documents from C:/Documents/research
```

### Fast Ingestion (Skip Graph)
```
@flexible-graphrag Ingest from ./sample-docs/ with skip_graph=true for faster processing (works with all data sources)
```

### Alfresco Multi-Select
```
@flexible-graphrag Ingest from Alfresco with this config: {"url": "https://alfresco.example.com", "username": "admin", "password": "password", "nodeDetails": [{"id": "abc123", "name": "report.pdf", "path": "/Shared/Reports/report.pdf", "isFile": true, "isFolder": false}]}
```

### Custom Text Processing
```
@flexible-graphrag Ingest this text: "Claude is an AI assistant created by Anthropic."
```

### Search and Q&A
```
@flexible-graphrag Search for "machine learning algorithms" in the documents
```

```
@flexible-graphrag What are the main conclusions from the research papers?
```

### Async Processing
```
@flexible-graphrag Check processing status for ID abc123
```

## Troubleshooting

### Common Issues

#### pipx Command Not Found
```bash
# Install pipx
python -m pip install --user pipx
pipx ensurepath
```

#### uvx Command Not Found
```bash
# Install uvx via uv
uv tool install uvx
```

#### Unicode Errors on Windows
- Windows configs include required environment variables automatically
- If issues persist, check that you're using the correct Windows config file

#### Backend Connection Error
- Ensure FastAPI backend is running on `localhost:8000`
- Check that `.env` file is properly configured
- Test backend directly: `curl http://localhost:8000/api/health`

#### Claude Desktop Not Recognizing Server
- Restart Claude Desktop after config changes
- Check config file path and JSON syntax
- Verify command exists: run `flexible-graphrag-mcp` or `uvx flexible-graphrag-mcp` in terminal

## Development

### Test Scripts
```bash
# Windows
.\test-installation.ps1

# macOS/Linux
./test-installation.sh
```

These scripts test both installation methods and help verify everything works correctly.

### Adding New Tools
1. Add tool function to `main.py` with `@mcp.tool()` decorator
2. Update tool list in README
3. Test with MCP Inspector for debugging

## MCP Inspector Integration

Use the configs in `mcp-inspector/` directory for debugging with the MCP Inspector tool. These work with both pipx and uvx installations and are platform-independent.