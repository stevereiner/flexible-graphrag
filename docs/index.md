---
hide:
  - toc
---

# Flexible GraphRAG

[![PyPI](https://img.shields.io/pypi/v/flexible-graphrag?label=flexible-graphrag&color=blue)](https://pypi.org/project/flexible-graphrag/)
[![Downloads](https://img.shields.io/pepy/dt/flexible-graphrag)](https://pepy.tech/project/flexible-graphrag)
[![PyPI MCP](https://img.shields.io/pypi/v/flexible-graphrag-mcp?label=flexible-graphrag-mcp&color=blue)](https://pypi.org/project/flexible-graphrag-mcp/)
[![Downloads MCP](https://img.shields.io/pepy/dt/flexible-graphrag-mcp)](https://pepy.tech/project/flexible-graphrag-mcp)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-green.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-blue)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=white)](https://react.dev/)
[![Angular](https://img.shields.io/badge/Angular-20-DD0031?logo=angular&logoColor=white)](https://angular.dev/)
[![Vue](https://img.shields.io/badge/Vue-3-4FC08D?logo=vue.js&logoColor=white)](https://vuejs.org/)
[![Docker Hub](https://img.shields.io/badge/Docker%20Hub-integratedsemantics-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/u/integratedsemantics)
[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-20B2AA)](https://deepwiki.com/stevereiner/flexible-graphrag)
[![Blog](https://img.shields.io/badge/Blog-integratedsemantics.org-orange)](https://integratedsemantics.org)
[![Supports Hyland OpenArch](https://img.shields.io/badge/Supports-Hyland%20OpenArch-0b5394.svg)](https://github.com/Hyland/OpenArch)

**Flexible GraphRAG** is an open source platform supporting document processing (Docling, LlamaParse, or LiteParse), knowledge graph auto-building, schemas, LlamaIndex LLMs, RAG and GraphRAG setup, hybrid search (fulltext, vector, graph), AI query, and AI chat capabilities. The backend uses Python, LlamaIndex, and FastAPI. Has Angular, React, and Vue TypeScript frontends. A MCP Server is also available. Currently supports 14 data sources, 10 vector databases, OpenSearch / Elasticsearch / BM25 search, 15 property graph databases, 4 RDF triple stores (Apache Jena Fuseki, Ontotext GraphDB, Oxigraph, Amazon Neptune RDF), Alfresco, and Nuxeo. Databases and their dashboards can be enabled in a provided Docker Compose layout. Optionally, the ingest pipeline, hybrid search, and AI query can run through customizable **Langflow** visual flows (12 custom Langflow components). As a further option, ingest can run on a **CocoIndex** (Rust engine) pipeline (`PIPELINE_BACKEND=cocoindex`) that reuses the same sources, targets, parsers and KG extractors, adding step-level memoization and automatic delete reconciliation. And optionally, **[Hyland OpenArch](https://github.com/Hyland/OpenArch)**, an AI-ready content repository for documents with their extracted text and vector embeddings, can be the search + vector store and the store for data sources and document state.

---

## What's New

- **12/27/26 — v0.12.0: Python 3.15, security fixes, timeouts**: Python 3.15 is supported, with free-threaded 3.15t as a developer preview (Chroma is not available on 3.15) (see [Python 3.15](ADVANCED/PYTHON-3.15.md)); security fixes: names taken from documents are cleaned once for every graph store, plus fixes in the RDF, Neptune, ArcadeDB, NebulaGraph and Gremlin / Cosmos DB adapters, in the read-only check on graph Q&A, and in the temp file names of content sources; timeouts so a stalled LLM call or graph question no longer hangs a search (`<PROVIDER>_TIMEOUT`, `GRAPH_QA_TIMEOUT`); the Docker UI containers also work on their own ports; and fixes for Neptune, Gremlin / Cosmos DB, NebulaGraph, ArcadeDB, Ladybug and OpenArch. Entity and relationship types with punctuation get a new name (`R&D` becomes `R_D`) when their documents are ingested again.
- **11/16/26 — v0.11.0: desktop app, Browse... source browsers, Docker-free config, federated backends**: an early version of a **Desktop App** (Tauri/Rust) around the React, Vue or Angular UI with the 5 Flexible GraphRAG tabs, that adds browsing, ingesting, searching and graph viewing (5th tab) of **local files and folders (can auto-sync)** along with all the other data sources (see [Desktop App](GETTING-STARTED/DESKTOP-APP.md)); in the desktop and web UIs, **Browse...** shows a file/folder browser in the **Alfresco, Nuxeo, CMIS, SharePoint, OneDrive, Box, S3, Azure Blob, GCS, Google Drive** data source forms (see [Sources tab](UI-GUIDE/UI-TAB-SOURCES.md#browse)); an optional lighter Docker-free config (e.g. for the desktop app): **SQLite** as the auto-sync incremental update state store (`INCREMENTAL_STATE_STORE=sqlite`) along with embedded stores such as LanceDB, BM25, LadybugDB (see [Docker-Free Setup](GETTING-STARTED/DOCKER-FREE-SETUP.md)); **Federated Flexible GraphRAG Backends**: search and AI query/chat that fuse results e.g. from a personal backend, plus a team one, plus a company one (`REMOTE_FG_BACKENDS`, see [Federated Backends](CONFIGURATION/FEDERATED-BACKENDS.md)).
- **11/10/26 — v0.10.0: Graph tab, Ollama fix**: a Graph tab in the React, Vue and Angular UIs showing the entities and relationships extracted from an ingest, search results, or AI answer sources, and from a document or folder in KG Spaces. Also an Ollama fix that keeps models on the GPU (new `OLLAMA_CONTEXT_WINDOW`, default 8192) (see [Ollama configuration](LLM/OLLAMA-CONFIGURATION.md)).
- **11/3/26 — v0.9.1: OpenArch in Docker Compose, faster KG extraction, security fixes, Python 3.15 prep**: OpenArch in the Flexible GraphRAG Docker Compose stack (`docker/includes/openarch.yaml`, not just in KG Spaces Deployment); faster KG extraction by raising `KG_EXTRACTION_WORKERS` (default 4; 8-16 with cloud LLMs); security fixes (see [SECURITY.md](https://github.com/stevereiner/flexible-graphrag/blob/main/SECURITY.md) for reporting and the deployment model): REST / MCP filesystem ingest only reads paths under `uploads/`, `SOURCE_PATHS` or the new `INGEST_ALLOWED_PATHS`; query injection fixed in the Memgraph, Apache AGE, ArcadeDB, Ladybug, Gremlin / Cosmos DB and NebulaGraph adapters and the RDF converter; and graph Q&A now runs only read queries, so a question can't get the LLM to change or delete graph data. Also preparatory work for Python 3.15 and free-threaded 3.15t (see [Python 3.15](ADVANCED/PYTHON-3.15.md)).
- **10/23/26 — v0.9.0: OpenArch, separate Graph / RDF, KG Spaces for Nuxeo**: Optional [Hyland OpenArch](https://github.com/Hyland/OpenArch) as the search + vector store (`ENABLE_OPENARCH`) and as the store for data sources and document state, with no PostgreSQL (`INCREMENTAL_STATE_STORE=openarch`) (see [usage](DATABASES/OPENARCH/OPENARCH.md)); separate Graph and RDF choices per row and ingest; a per-user Jobs list; a title bar with Dark / Light theme in the Angular UI library; and [KG Spaces for Nuxeo](https://github.com/stevereiner/kg-spaces-nuxeo) (Add to KG Spaces and Ask from Nuxeo Web UI).
- **10/19/26 — v0.8.6: Sign-in and permission-aware search for every source**: Alfresco, Nuxeo, CMIS, SharePoint / OneDrive, Box, Google Drive / Cloud Storage, Azure Blob and Amazon S3, with one sign-in pill in the header whose drop-down signs you in and out of each data source and server, and a Sources picker, in all the UIs and KG Spaces; signed S3 / Azure Blob links that open the file; per-row Processing columns for every source and a Deep checkbox; MCP permission levels and browser sign-in. See the [Sign-In Guide](DATA-SOURCES/SIGN-IN-GUIDE.md).
- **10/17/26 — v0.8.5: Sign in to Alfresco, permission-aware search, form cleanup**: A sign-in in the React, Vue and Angular UIs, so search and AI chat answer only from Alfresco documents you may read (with a server picker in the sign-in dialog when several Alfresco servers are in the stores); the Alfresco source form can ingest using the sign-in. The MCP server's search and query tools filter by Alfresco permissions too (pass the user's ticket or credentials). Data-source forms no longer pre-fill credentials or get autofilled by the browser, and KG Spaces can ingest from another Alfresco server (in Other Sources, after adding `alfresco` to its `enabledSources` config; KG Spaces search still covers only the Alfresco server ACA is signed in to).
- **10/10/26 — v0.8.4: Source documents and open links**: Hybrid search results (graph and RDF too) and AI query / AI chat answers name the documents they came from, as links: Alfresco documents open in the **Alfresco Content App viewer** over their folder (or Share), Nuxeo in its Web UI, web pages and Wikipedia at their URL, and YouTube at the transcript segment's time. In KG Spaces, closing ACA's viewer returns to your search results and chat. KG Spaces hybrid search returns full results again, and ArcadeDB moves to 26.10.1.
- **10/8/26 — v0.8.3: Per-row Processing tab, Jobs, scoped Ask, permission-aware answers**: The Processing tab now has per-row **Search+Vector**, **Graphs** and **Auto Sync** checkbox columns (Alfresco, Nuxeo and file uploads initially), so besides ingesting you can toggle vector+search, graphs and auto sync row by row; plus a **Jobs** sub-tab and **Run in background**. KG Spaces adds **Ask KG Spaces about this document / folder** (then ask in AI chat). Hybrid search, AI query and AI chat answer only from documents the signed-in Alfresco user may read.
- **10/2/26 — v0.8.2: Shared Angular UI library, KG Spaces for ACA**: The Angular frontend's tab components are now a shared library, published on npm as [`@flexible-graphrag/angular-ui`](https://www.npmjs.com/package/@flexible-graphrag/angular-ui) and used by the new [KG Spaces for Alfresco Content App](https://github.com/stevereiner/kg-spaces-aca) (kg-spaces-aca), redone as an Apache 2.0 ACA extension: multi-select Alfresco files and folders in ACA's file lists, plus an **OTHER SOURCES** tab for the other data sources. Processing tab rows show whether they are already synced or ingested, so the same files are not ingested twice.
- **9/16/26 — v0.8.1: Alfresco 26.2, Alfresco OpenSearch / Elasticsearch, upload fix**: Alfresco Docker stack upgraded to Community 26.2.0, support for Alfresco OpenSearch and Elasticsearch (shared with the Flexible GraphRAG app or dedicated), and a file upload data source path-traversal fix.
- **8/18/26 — v0.8.0: CocoIndex Integration (optional)**: Rust-backed [CocoIndex](https://github.com/cocoindex-io/cocoindex) ingest pipeline (`PIPELINE_BACKEND=cocoindex`) that mixes CocoIndex connectors with Flexible GraphRAG sources (including event detectors), parsers, chunkers, embeddings, and LlamaIndex/LangChain KG extractors, writing to all 15 property graph, 10 vector, 4 RDF and 3 search stores. Adds step-level memoization and automatic delete reconciliation; same UI / REST / MCP. Also runs standalone via `cocoindex update app.py`. Mutually exclusive with `ENABLE_INCREMENTAL_UPDATES=true` and `ENABLE_LANGFLOW_FLOWS=true`. Now with **custom KG extractors** (`KG_EXTRACTOR_BACKEND` accepts your own `KGExtractor`, which can delegate unrecognised documents to the built-in one) and **entity resolution** (`ENTITY_RESOLUTION=normalize|llm`). New **meeting-notes example** ([`examples/cocoindex/meeting_notes_graph_any/`](https://github.com/stevereiner/flexible-graphrag/tree/main/examples/cocoindex/meeting_notes_graph_any)) — a CocoIndex example ported to run against any configured graph store and source. See [CocoIndex Integration](GETTING-STARTED/COCOINDEX-INTEGRATION.md).
- **8/8/26 — v0.7.2: Nuxeo data source, Alfresco OAuth2/ticket, ACS 26.1, MCP OAuth**: **Nuxeo** added as a data source across all 3 UIs plus REST/MCP, with basic / token / OAuth2 auth and real-time incremental sync via the Nuxeo audit event stream (Kafka). **Alfresco OAuth2 and ticket** authentication added for initial ingest and real-time sync. **Alfresco Community 26.1** Docker upgrade. The **MCP server** gained optional OAuth2 on its transport and moved to **FastMCP 3**.
- **7/20/26 — v0.7.1: LiteParse, Langflow Docker, MS Graph delta**: Document processing supports **LiteParse** alongside **Docling** and **LlamaParse**. Langflow integration ships with fixes and an optional **Langflow Docker** image bundling the 12 "Flexible" components. **MS Graph delta query** support added for more efficient incremental updates from SharePoint and OneDrive.
- **7/5/26 — Langflow Visual Flows (optional)**: The ingest pipeline, hybrid search, and AI query can run through customizable [Langflow](https://www.langflow.org/) flows (12 custom Flexible GraphRAG components), using your existing `.env` config. See [Langflow Integration](GETTING-STARTED/LANGFLOW-INTEGRATION.md).
- **5/6/26 — 15 Property Graph Databases**: 8 supported on both LlamaIndex and LangChain, 1 LI-only (Google Cloud Spanner Graph), 6 LC-only (ArangoDB, Apache AGE, Azure Cosmos DB for Gremlin, Apache HugeGraph, SurrealDB, TigerGraph). AWS Neptune RDF/SPARQL added.
- **5/5/26 — Full LangChain Support**: Added full peer-framework support for LangChain alongside LlamaIndex. All 8 original property graph databases (Neo4j, ArcadeDB, FalkorDB, Ladybug, Memgraph, NebulaGraph, Amazon Neptune, Neptune Analytics) now work with both frameworks. 7 new LangChain-only property graph databases added: ArangoDB, Apache AGE, Azure Cosmos DB for Gremlin, Apache HugeGraph, SurrealDB, TigerGraph, and Google Cloud Spanner. All 10 vector databases, all 3 search engines, and all LLM and embedding providers work with both LlamaIndex and LangChain. Every stage of the ingestion pipeline and retrieval fusion can be configured independently — chunking, KG extraction, graph write, vector write, search write, and retrieval fusion. Note: data source reading (first stage) is LlamaIndex only; RDF graph database store adapters are framework-independent with LangChain Text-to-SPARQL retrieval.
- **RDF/Ontology Support**: Flexible GraphRAG now supports RDF-based ontologies for both property graph databases and RDF triple store databases (Graphwise Ontotext GraphDB, Fuseki, and Oxigraph). Document ingestion with KG extraction, auto incremental data source change detection, and UI search (hybrid search, AI query, and AI chat) are all supported with both database types.
- **Incremental Auto-Sync**: Flexible GraphRAG supports **automatic incremental updates** (Optional) from most data sources, keeping your Vector, Search and Graph databases synchronized in real-time or near real-time.
- **KG Spaces Integration**: [KG Spaces Integration of Flexible GraphRAG in Alfresco ACA Client](https://github.com/stevereiner/kg-spaces-aca) — integrates the Flexible GraphRAG Angular UI as an extension plugin within the Alfresco Content Application.

---

## Features

- **Hybrid Search**: A configurable hybrid search system that combines vector search, full-text search, and graph GraphRAG
- **Knowledge Graph GraphRAG**: Extracts entities and relationships from documents to auto create graphs in property graph databases for GraphRAG. Configuration for schemas to use or use as a starting point for LLM to expand on is supported.
- **RDF/Ontology Support**: Load OWL/RDFS ontologies to guide KG extraction into any property graph or RDF store; SPARQL 1.1 queries; RDF 1.2 triple annotations; full UI pipeline (ingest, hybrid search, AI query/chat, incremental auto-sync). See [RDF Graph Databases](DATABASES/RDF/RDF-STORE-USER-GUIDE.md).
- **15 Property Graph Databases**: 9 on both LI+LC (Neo4j, ArcadeDB, FalkorDB, Ladybug, Memgraph, NebulaGraph, Amazon Neptune, Neptune Analytics, Google Cloud Spanner), 6 LC-only (ArangoDB, Apache AGE, Cosmos Gremlin, HugeGraph, SurrealDB, TigerGraph) — with KG extraction, hybrid search, and AI query/chat
- **4 RDF Triple Stores**: Apache Jena Fuseki, Ontotext GraphDB, Oxigraph, Amazon Neptune RDF
- **10 Vector Databases**: Qdrant, Elasticsearch, OpenSearch, Neo4j, Chroma, Milvus, Weaviate, Pinecone, PostgreSQL pgvector, LanceDB — for semantic similarity search
- **3 Search Databases**: Elasticsearch, OpenSearch, BM25 (built-in) — for full-text search and hybrid ranking
- **Hyland OpenArch (optional)**: [Hyland OpenArch](https://github.com/Hyland/OpenArch), an AI-ready content repository for documents with their extracted text and vector embeddings, as a combined search + vector store (`ENABLE_OPENARCH=true`) and/or as the auto-sync state store in place of PostgreSQL (`INCREMENTAL_STATE_STORE=openarch`), with per-folder / per-document scope rules — see [Hyland OpenArch](DATABASES/OPENARCH/OPENARCH.md)
- **LLM providers (KG extraction & chat)**: Ollama, OpenAI, Azure OpenAI, Google Gemini, Anthropic Claude, Google Vertex AI, Amazon Bedrock, Groq, Fireworks AI, OpenAI-compatible endpoints (`openai_like`), OpenRouter, LiteLLM proxy, and vLLM — configurable via `LLM_PROVIDER`; see [LLM & Embedding Config](LLM/LLM-EMBEDDING-CONFIG.md)
- **Embedding providers**: OpenAI, Ollama, Azure OpenAI, Google GenAI, Vertex AI, Bedrock, Fireworks, OpenAI-like (`EMBEDDING_KIND=openai_like`), and LiteLLM — see [LLM Configuration](LLM/LLM-EMBEDDING-CONFIG.md)
- **Configurable Architecture**: LlamaIndex provides abstractions for allowing multiple vector databases, property graph databases, RDF triple stores, search engines, and LLM providers to be supported
- **Document Processing**: Docling (default), LlamaParse (cloud API), or LiteParse (local, lightweight) document parsing.
- **14 Data Sources**: 10 with incremental auto sync (Alfresco, Nuxeo, SharePoint, OneDrive, Box, Google Drive, Amazon S3, Google Cloud Storage, Azure Blob Storage, Filesystem) and 4 without (CMIS, Web Pages, Wikipedia, YouTube).
- **Sign-In and Permission-Aware Search**: One sign-in pill in the header whose drop-down signs users in and out of each repository and cloud service; hybrid search, AI query and AI chat then use only the documents that user may read, and a **Sources** picker limits a question to chosen sources.
- **Observability**: Built-in OpenTelemetry instrumentation with automatic LlamaIndex tracing, Prometheus metrics, Jaeger traces, and Grafana dashboards for production monitoring
- **FastAPI Server with REST API**: Python based FastAPI server with REST APIs for document ingesting, hybrid search, AI query, and AI chat.
- **MCP Server**: MCP server providing Claude Desktop and other MCP clients with tools for document/text ingesting (all 14 data sources), hybrid search, and AI query. Uses FastAPI backend REST APIs.
- **UI Clients**: Angular, React, and Vue UI clients support choosing the data source (filesystem, Alfresco, CMIS, etc.), ingesting documents, performing hybrid searches, AI queries, and AI chat. The UI clients use the REST APIs of the FastAPI backend.
- **Docker Deployment Flexibility**: Supports both standalone and Docker deployment modes. Docker infrastructure provides modular database selection via docker-compose includes — vector, graph, search engines, and Alfresco can be included or excluded with a single comment. Choose between hybrid deployment (databases in Docker, backend and UIs standalone) or full containerization.

---

## System Components

### FastAPI Backend (`/flexible-graphrag`)

- **REST API Server**: Provides endpoints for document ingestion, search, and AI query/chat
- **Hybrid Search Engine**: Combines vector similarity (RAG), fulltext (BM25), and graph traversal (GraphRAG)
- **Document Processing**: Advanced document conversion with Docling, LlamaParse, and LiteParse integration
- **Configurable Architecture**: Environment-based configuration for all components
- **Async Processing**: Background task processing with real-time progress updates

### MCP Server (`/flexible-graphrag-mcp`)

- **MCP Client support**: Model Context Protocol server for Claude Desktop and other MCP clients
- **Full API Parity**: Tools like `ingest_documents()` support all 14 data sources with source-specific configs: filesystem, repositories (Alfresco, SharePoint, Box, CMIS, Nuxeo), cloud storage, web; `skip_graph` flag for all data sources; `paths` parameter for filesystem/Alfresco/CMIS; Alfresco also supports `nodeDetails` list (multi-select for KG Spaces)
- **Additional Tools**: `search_documents()`, `query_documents()`, `ingest_text()`, system diagnostics, and health checks
- **Dual Transport**: HTTP mode for debugging, stdio mode for production
- **Tool Suite**: 12 tools for document processing, search, sign-in and system management (14 with `MCP_BROWSER_SIGN_IN=true`); search and query can be permission-filtered per user (three levels)
- **Multiple Installation**: pipx system installation or uvx no-install execution

### UI Clients (`/flexible-graphrag-ui`)

- **Angular Frontend**: Material Design with TypeScript
- **React Frontend**: Modern React with Vite and TypeScript
- **Vue Frontend**: Vue 3 Composition API with Vuetify and TypeScript
- **Unified Features**: All clients support the 4 tab views, async processing, progress tracking, and cancellation

### Docker Infrastructure (`/docker`)

- **Modular Database Selection**: Include/exclude vector, graph, and search engines, and Alfresco with single-line comments
- **Flexible Deployment**: Hybrid mode (databases in Docker, apps standalone) or full containerization
- **NGINX Reverse Proxy**: Unified access to all services with proper routing
- **Built-in Database Dashboards**: Most server dockers also provide built-in web interface dashboards (Neo4j browser, ArcadeDB, FalkorDB, OpenSearch, etc.)
- **Separate Dashboards**: Additional dashboard dockers are provided: including Kibana for Elasticsearch and optional Ladybug Explorer (see `docker/includes/ladybug-explorer.yaml`).

---

## Where to start

| | |
|---|---|
| **[Getting Started](GETTING-STARTED/GETTING-STARTED.md)** | Prerequisites, setup overview, Python backend, frontend setup |
| **[Docker Deployment](GETTING-STARTED/DOCKER-DEPLOYMENT.md)** | Modular docker-compose — pick your databases, start one command |
| **[Docker-Free Setup](GETTING-STARTED/DOCKER-FREE-SETUP.md)** | Embedded stores (LanceDB, BM25, LadybugDB) and SQLite — no Docker, no database servers |
| **[Desktop App](GETTING-STARTED/DESKTOP-APP.md)** | Desktop app (early version): local files and folders, its own backend |
| **[Configuration](DATABASES/DATABASE-CONFIGURATION.md)** | Database configuration, schema examples, LangChain config |
| **[UI Guide](UI-GUIDE/UI-GUIDE.md)** | 5-tab interface: Sources → Processing → Search → Chat → Graph |
| **[Data Sources](DATA-SOURCES/OVERVIEW.md)** | 14 sources: S3, Azure Blob, GCS, OneDrive, Alfresco, Nuxeo, CMIS, Wikipedia, YouTube … |
| **[Databases](DATABASES/GRAPH-DATABASES/README-neo4j.md)** | Property graph, RDF triple stores, vector databases, search databases |
| **[MCP Server](MCP/MCP-SERVER.md)** | 12 tools for Claude Desktop, Cursor, and other MCP clients |
| **[Developer](DEVELOPER/REST-API.md)** | REST API, MCP Tools, Observability, Testing & Debugging |
