# Python 3.15 and 3.15t (free-threaded)

Flexible GraphRAG supports **Python 3.12-3.15** (`requires-python = ">=3.12,<3.16"` in
`flexible-graphrag/pyproject.toml`).

- **Python 3.15** (the regular build, with the GIL) is **supported**, with one exception: **Chroma**
  is not available.
- **Python 3.15t** (the free-threaded build, no GIL) is a **developer preview**: most of the backend
  runs with the GIL off, but several stores and parsers are missing and installing takes manual
  steps.

Status as of **2026-12-16** (Python 3.15.3 and 3.15.3t, Windows).

## Python 3.15 (regular, with the GIL): supported

### Install

Same as on 3.12-3.14, no extra files or settings:

```bash
cd flexible-graphrag
uv pip install -e .
uv pip install --override extras-overrides.txt -e ".[langchain,langchain-extras]"   # optional LangChain extras
```

### What is not available on 3.15

| Feature | Why |
| --- | --- |
| **Chroma** vector store | chromadb needs onnxruntime, which has no Python 3.15 build yet. `pyproject.toml` leaves `chromadb`, `llama-index-vector-stores-chroma` and `langchain-chroma` out on 3.15 (`python_version < '3.15'`), so the install works; choose another vector store in `.env`. |
| **Langflow** flow mode | langflow / lfx declare `requires-python <3.15`: run Langflow in its own 3.14 venv ([Langflow integration](../GETTING-STARTED/LANGFLOW-INTEGRATION.md)). |

Don't install chromadb by hand on 3.15: the resolver falls back to chromadb 0.3.23 (2023), which
the Chroma integrations can't use, and it upgrades transformers and huggingface-hub to new major
versions.

### Tested on 3.15

- **3.15.3 (2026-12-16):** ingest, hybrid search, AI query and chat with **Qdrant**, Elasticsearch,
  Neo4j and GraphDB RDF, with the **docling** parser.
- **3.15.0 (October 2026):** ingest of PDF / DOCX / PPTX / XLSX with the **liteparse** and
  LlamaParse parsers, the LangChain backend (`*_BACKEND=langchain`) with the LangChain extras, the
  CocoIndex pipeline, filesystem incremental updates.
- **ArcadeDB, FalkorDB, OpenArch** (search + vector and sync-state store) and **Alfresco** auto
  sync were tested on 3.15.3t (below) and 3.14, which covers the same code.
- **LadybugDB** installs on 3.15 (ladybug 0.23.1 ships 3.15 wheels) but has not been run
  end-to-end on 3.15 yet.

## Python 3.15t (free-threaded, no GIL): developer preview

### Status

- **Works, with the GIL off the whole run:** LlamaIndex core; OpenAI LLM and embeddings; the full
  LangChain backend; Neo4j, ArcadeDB and FalkorDB property graphs; Elasticsearch and OpenSearch;
  GraphDB RDF; OpenArch (store and sync-state store); Alfresco auto sync; filesystem incremental
  updates; the LlamaParse parser.
- **Works, degraded:** **docling**, with its pypdfium2 PDF backend and no PDF table structure
  (docling-parse and opencv have no free-threaded build). It also turns the GIL back on (see
  below).
- **Not available:**

  | Area | Why |
  | --- | --- |
  | Qdrant, Weaviate, Milvus, GCS Pub/Sub sync | grpcio has no free-threaded wheel (and is a huge C++ build) |
  | LadybugDB | ladybug has a 3.15 wheel but no free-threaded one |
  | Chroma | onnxruntime has no 3.15 build (as on regular 3.15) |
  | Pinecone, LanceDB | no free-threaded wheels (LanceDB ships abi3 wheels only) |
  | Postgres pgvector | psycopg2-binary / psycopg-binary have no free-threaded wheel |
  | LiteLLM provider | litellm ships abi3 wheels only; older versions need fastuuid (no free-threaded wheel) |
  | liteparse parser | no free-threaded wheel; its source build compiles Tesseract / Leptonica |
  | CocoIndex pipeline | no free-threaded wheel; huge Rust + C source build |
  | MCP server on Windows | `mcp` needs pywin32, which has no free-threaded wheel |
  | Langflow | declares `requires-python <3.15` |

  The current list, with the date it was last checked against PyPI, is
  [`scripts/py315t-overrides.txt`](https://github.com/stevereiner/flexible-graphrag/blob/main/scripts/py315t-overrides.txt).
- **The GIL comes back whenever lxml loads.** lxml (6.2.1) has a free-threaded wheel but doesn't
  declare itself GIL-free, so Python re-enables the GIL when it is imported. docling loads it, and
  so do the web readers; RDF search no longer does (`GRAPHDB_SPARQL_RESULTS_FORMAT=json`, the
  default).
- **Speed:** one thread is 0-7% slower than with the GIL. CPU-bound work on several threads
  (chunking, rdflib, pydantic) scales 3-5x at 8 threads, where the GIL build doesn't scale at all.
  But an ingest is about 96% waiting on the LLM, embeddings and databases, so a single ingest is
  no faster. Raising `KG_EXTRACTION_WORKERS` (with a cloud LLM) helps ingest time far more.

### Install (developer preview)

Use the python.org free-threaded build: `py install 3.15t` on Windows (`python3.15t` elsewhere).

1. Create the venv:

   ```bash
   py -3.15t -m venv venv-3.15t        # Windows; python3.15t -m venv venv-3.15t elsewhere
   ```

   With the venv active, `python -c "import sys; print(sys._is_gil_enabled())"` prints `False`.

2. **Build the packages that have no free-threaded wheel, one at a time.** Free-threaded Python
   can't use abi3 (stable-ABI) wheels, so these must be compiled from source (Windows needs the
   MSVC build tools; the Rust ones need a recent Rust):

   - Rust: `tokenizers`, `hf-xet`, `safetensors`, `watchfiles`
   - C: `zstandard`, `simsimd`, `cityhash`, `psutil`, `pycryptodomex`, `google-crc32c`
   - pure Python, source only: `feedfinder2`, `jieba3k`, `tinysegmenter`, `wikipedia`

   ```bash
   uv pip install --no-deps tokenizers      # and so on, one package per command
   ```

   Build them **one at a time**: several large builds at once can exhaust memory. Don't try to
   build the packages that `scripts/py315t-overrides.txt` leaves out (grpcio, docling-parse,
   liteparse, ladybug, cocoindex ...): they are very large C++ / Rust builds.

3. Install the backend with the overrides file, from the `flexible-graphrag` directory, with
   `--no-build` so uv never starts a source build:

   ```bash
   cd flexible-graphrag
   uv pip install --no-build --override ../scripts/py315t-overrides.txt -e .
   ```

   Optional, the LangChain extras (both overrides files):

   ```bash
   uv pip install --no-build --override ../scripts/py315t-overrides.txt --override extras-overrides.txt -e ".[langchain,langchain-extras]"
   ```

   If a package has no usable wheel, `--no-build` stops with its name instead of compiling it:
   build it as in step 2 if it is small, else add it to your copy of the overrides file.

4. Optional, docling (a subset without docling-parse and opencv):

   ```bash
   uv pip install --no-build "docling-slim[convert-core,format-pdf-pypdfium2,format-docx,format-pptx,format-xlsx,models-local]"
   ```

   If you add `-U` to upgrade it, uv upgrades every package in the resolution; afterwards put back
   `python-dateutil==2.9.0.post0` (botocore and falkordb need `<3`) and `fsspec==2025.12.0`
   (gcsfs and s3fs pin it exactly).

5. In `.env`, choose stores and a parser from the "works" list above, e.g. Elasticsearch or
   OpenSearch for vector and search, Neo4j, GraphDB, and `DOCUMENT_PARSER=llamaparse` (or docling).
   Start the backend as usual (`python start.py`). To see whether anything turned the GIL back on,
   start it with `python -W always::RuntimeWarning start.py`: Python then logs which module
   re-enabled it.

### Code changes made for 3.15t, and why

Each one is because of a package that has no free-threaded build, or one that turns the GIL back
on. Normal installs behave as before.

- **LLM and embedding imports are lazy** (`llamaindex/llm/llm_factory.py`, `embedding_factory.py`):
  Groq, OpenRouter, OpenAI-like and LiteLLM are imported only when that provider is used. The
  OpenAI-like module imports transformers (needs tokenizers) and LiteLLM needs fastuuid; with no
  3.15t builds, importing them at module load stopped the backend from starting at all.
- **Docling without docling-parse or opencv** (`process/document_processor.py`): the PDF backend
  falls back to docling's pypdfium2 backend when docling-parse (C++) isn't installed, and PDF table
  structure (TableFormer imports opencv) is skipped when opencv isn't. Neither has a 3.15t wheel.
- **GCS detector without grpcio** (`incremental_updates/detectors/gcs_detector.py`): without
  grpcio, `google.cloud.pubsub_v1` fails with an AttributeError instead of an ImportError. The
  ingest endpoint imports the incremental-update modules even when they're off, so every ingest
  returned HTTP 500.
- **GraphDB RDF search asks for SPARQL JSON** (`GRAPHDB_SPARQL_RESULTS_FORMAT`, default `json`;
  `xml` = the old behaviour): rdflib's SPARQL XML result parser imports lxml, which turned the GIL
  back on at the first RDF query. With `json`, ASK / SELECT come back as SPARQL JSON and CONSTRUCT
  as Turtle, with identical results.
- **`pyarrow` declared as a dependency:** the OpenArch store writes chunks as Parquet with pyarrow,
  which was only installed through LanceDB (not installable on 3.15t). This affects every Python
  version without LanceDB.
- **Timeouts on LangChain LLM calls and graph Q&A** (all Python versions): a stalled LLM request
  in the RDF / graph Q&A retriever once held an AI query and blocked Ctrl-C on 3.15t. The
  LangChain chat models now use the same `<PROVIDER>_TIMEOUT` as the LlamaIndex side (default
  120s), and `GRAPH_QA_TIMEOUT` (default 60s, 0 = no limit) leaves a slow graph Q&A retriever out
  of that one search instead of waiting for it.
