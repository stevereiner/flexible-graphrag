"""Offline unit tests for the HydraDB property graph adapter.

The neo4j driver is mocked. These tests do not need a running HydraDB server.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "flexible-graphrag"))

pytestmark = pytest.mark.unit


class FakeRecord(dict):
    def data(self):
        return dict(self)


class FakeDriver:
    def __init__(self, rows=None):
        self.calls = []
        self.closed = False
        self.database = None
        self._rows = list(rows or [])

    def session(self, database=None):
        self.database = database
        driver = self

        class _Session:
            def __enter__(self_inner):
                return self_inner

            def __exit__(self_inner, *args):
                return False

            def run(self_inner, query, params=None):
                text = getattr(query, "text", query)
                metadata = getattr(query, "metadata", None)
                driver.calls.append({"query": text, "params": params or {}, "metadata": metadata})
                return [FakeRecord(r) for r in driver._rows]

        return _Session()

    def close(self):
        self.closed = True


def _store(driver=None, **kwargs):
    from llamaindex.graph.adapters.hydradb_adapter import HydraDBPropertyGraphStore
    return HydraDBPropertyGraphStore(driver=driver or FakeDriver(), **kwargs)


def _assert_hydradb_cypher(query: str) -> None:
    upper = query.upper()
    assert "RETURN *" not in upper
    assert " ON CREATE" not in upper
    assert " ON MATCH" not in upper
    assert "CREATE UNIQUE" not in upper
    assert "DB.SCHEMA" not in upper
    assert "APOC" not in upper
    assert "]-(" not in query  # undirected
    # whole-node returns
    assert "RETURN N\n" not in upper + "\n"
    assert not upper.strip().endswith("RETURN N")


# ── config ───────────────────────────────────────────────────────────────────

def test_property_graph_type_hydradb():
    from config import PropertyGraphType, GraphDBType
    assert PropertyGraphType.HYDRADB == "hydradb"
    assert GraphDBType.HYDRADB == "hydradb"


def test_hydradb_config_defaults_and_env(monkeypatch):
    from config import Settings, PropertyGraphType

    for key in ("HYDRADB_URL", "HYDRADB_TOKEN", "HYDRADB_USERNAME", "HYDRADB_PASSWORD",
                "HYDRADB_DATABASE", "HYDRADB_CELL_ID", "HYDRADB_GRAPH_DB_CONFIG",
                "GRAPH_DB_CONFIG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PG_GRAPH_DB", "hydradb")
    cfg = Settings()
    assert cfg.pg_graph_db == PropertyGraphType.HYDRADB
    assert cfg.graph_db_config["url"] == "bolt://127.0.0.1:7687"
    assert cfg.graph_db_config["database"] == "default"
    assert cfg.graph_db_config["token"] in (None, "")
    assert cfg.hydradb_url == "bolt://127.0.0.1:7687"
    assert cfg.hydradb_database == "default"

    monkeypatch.setenv("HYDRADB_URL", "bolt://hydradb.example:7687")
    monkeypatch.setenv("HYDRADB_TOKEN", "tok")
    monkeypatch.setenv("HYDRADB_USERNAME", "neo4j")
    monkeypatch.setenv("HYDRADB_PASSWORD", "secret")
    monkeypatch.setenv("HYDRADB_DATABASE", "kg")
    monkeypatch.setenv("HYDRADB_CELL_ID", "cell-0")
    cfg = Settings()
    assert cfg.graph_db_config["url"] == "bolt://hydradb.example:7687"
    assert cfg.graph_db_config["token"] == "tok"
    assert cfg.graph_db_config["username"] == "neo4j"
    assert cfg.graph_db_config["password"] == "secret"
    assert cfg.graph_db_config["database"] == "kg"
    assert cfg.graph_db_config["cell_id"] == "cell-0"


# ── driver auth / metadata ───────────────────────────────────────────────────

def test_driver_bearer_auth():
    driver = FakeDriver()
    with patch("neo4j.GraphDatabase.driver", return_value=driver) as gd, \
         patch("neo4j.bearer_auth", return_value="BEARER") as bearer:
        from llamaindex.graph.adapters.hydradb_adapter import HydraDBPropertyGraphStore
        store = HydraDBPropertyGraphStore(url="bolt://127.0.0.1:7687", token="abc")
        bearer.assert_called_once_with("abc")
        gd.assert_called_once()
        assert gd.call_args.kwargs.get("auth") == "BEARER" or gd.call_args[1].get("auth") == "BEARER"
        store.close()


def test_driver_basic_auth():
    driver = FakeDriver()
    with patch("neo4j.GraphDatabase.driver", return_value=driver) as gd:
        from llamaindex.graph.adapters.hydradb_adapter import HydraDBPropertyGraphStore
        HydraDBPropertyGraphStore(username="neo4j", password="pw")
        assert gd.call_args.kwargs.get("auth") == ("neo4j", "pw") or gd.call_args[1].get("auth") == ("neo4j", "pw")


def test_driver_no_auth():
    driver = FakeDriver()
    with patch("neo4j.GraphDatabase.driver", return_value=driver) as gd:
        from llamaindex.graph.adapters.hydradb_adapter import HydraDBPropertyGraphStore
        HydraDBPropertyGraphStore()
        auth = gd.call_args.kwargs.get("auth") if gd.call_args.kwargs else gd.call_args[1].get("auth")
        assert auth is None


def test_cell_id_transaction_metadata():
    driver = FakeDriver()
    store = _store(driver, cell_id="cell-0")
    store.structured_query("MATCH (n:__Node__) RETURN n.li_id AS li_id")
    assert driver.calls[0]["metadata"] == {"hydradb.cell_id": "cell-0"}
    assert driver.database == "default"


def test_no_cell_id_omits_metadata():
    driver = FakeDriver()
    store = _store(driver)
    store.structured_query("MATCH (n:__Node__) RETURN n.li_id AS li_id")
    assert driver.calls[0]["metadata"] is None


# ── store methods ────────────────────────────────────────────────────────────

def test_upsert_nodes_entity_and_chunk_skip_embeddings():
    from llama_index.core.graph_stores.types import EntityNode, ChunkNode
    driver = FakeDriver()
    store = _store(driver)
    store.upsert_nodes([
        EntityNode(name="Ann", label="PERSON", properties={
            "id": "Ann", "role": "lead", "embedding": [0.1, 0.2], "meta": {"k": "v"},
        }),
        ChunkNode(text="Ann works here", id_="chunk-1", properties={
            "ref_doc_id": "doc-1", "embedding": [0.3],
        }),
    ])
    queries = [c["query"] for c in driver.calls]
    assert queries
    for q in queries:
        _assert_hydradb_cypher(q)
        assert "MERGE" in q and "SET" in q
        assert "ON CREATE" not in q
    entity_call = driver.calls[0]
    assert isinstance(entity_call["params"]["id"], int)
    assert entity_call["params"]["p_li_id"] == "Ann"
    assert "embedding" not in str(entity_call["params"])
    chunk_call = driver.calls[1]
    assert chunk_call["params"]["p_li_id"] == "chunk-1"
    assert "Chunk" in chunk_call["query"]


def test_upsert_relations_sanitizes_type_and_writes_mentions():
    from llama_index.core.graph_stores.types import Relation
    driver = FakeDriver()
    store = _store(driver)
    store.upsert_relations([
        Relation(label="WORKS FOR`) DETACH DELETE n //", source_id="Ann", target_id="Acme",
                 properties={"triplet_source_id": "chunk-1", "doc_id": "doc-1"}),
    ])
    queries = [c["query"] for c in driver.calls]
    for q in queries:
        _assert_hydradb_cypher(q)
        assert "DETACH DELETE" not in q
        assert "`" not in q
    assert any("MENTIONS" in q for q in queries)
    rel_types = store.get_schema()["relationship_types"]
    assert "MENTIONS" in rel_types
    assert all(t.replace("_", "").isalnum() or "_" in t for t in rel_types)


def test_get_uses_explicit_projections():
    driver = FakeDriver(rows=[{
        "li_id": "Ann", "name": "Ann", "label": "PERSON", "text": None,
        "ref_doc_id": None, "doc_id": None, "triplet_source_id": None,
        "props_json": None, "hydra_id": 1,
    }])
    store = _store(driver)
    nodes = store.get(ids=["Ann"])
    q = driver.calls[0]["query"]
    _assert_hydradb_cypher(q)
    assert "n.li_id AS li_id" in q
    assert "RETURN n " not in q and "RETURN *" not in q
    assert nodes[0].name == "Ann"
    assert nodes[0].id == "Ann"


def test_get_triplets_directed_typed():
    driver = FakeDriver(rows=[{
        "a_li_id": "Ann", "a_name": "Ann", "a_label": "PERSON", "a_text": None,
        "a_ref_doc_id": None, "a_doc_id": None, "a_triplet_source_id": None, "a_props_json": None,
        "r_label": "WORKS_FOR", "r_doc_id": "doc-1", "r_ref_doc_id": None,
        "r_triplet_source_id": None, "r_props_json": None,
        "b_li_id": "Acme", "b_name": "Acme", "b_label": "ORG", "b_text": None,
        "b_ref_doc_id": None, "b_doc_id": None, "b_triplet_source_id": None, "b_props_json": None,
        "a_hydra_id": 1, "b_hydra_id": 2,
    }])
    store = _store(driver)
    store._rel_types.add("WORKS_FOR")
    trips = store.get_triplets(relation_names=["WORKS_FOR"])
    q = driver.calls[0]["query"]
    _assert_hydradb_cypher(q)
    assert "-[r:WORKS_FOR]->" in q
    assert trips[0][1].label == "WORKS_FOR"
    assert trips[0][0].id == "Ann" and trips[0][2].id == "Acme"


def test_get_rel_map_respects_limit_and_typed_direction():
    driver = FakeDriver(rows=[{
        "a_li_id": "Ann", "a_name": "Ann", "a_label": "PERSON", "a_text": None,
        "a_ref_doc_id": None, "a_doc_id": None, "a_triplet_source_id": None, "a_props_json": None,
        "r_label": "KNOWS", "r_doc_id": None, "r_ref_doc_id": None,
        "r_triplet_source_id": None, "r_props_json": None,
        "b_li_id": "Bob", "b_name": "Bob", "b_label": "PERSON", "b_text": None,
        "b_ref_doc_id": None, "b_doc_id": None, "b_triplet_source_id": None, "b_props_json": None,
        "a_hydra_id": 1, "b_hydra_id": 2,
    }])
    store = _store(driver)
    store._rel_types.add("KNOWS")
    from llama_index.core.graph_stores.types import EntityNode
    trips = store.get_rel_map([EntityNode(name="Ann", label="PERSON")], depth=1, limit=5)
    assert trips
    for call in driver.calls:
        _assert_hydradb_cypher(call["query"])
        assert "-[r:KNOWS]->" in call["query"]
        assert "LIMIT" in call["query"]


def test_delete_ref_doc_id_string():
    driver = FakeDriver()
    store = _store(driver)
    store._rel_types.update({"WORKS_FOR", "MENTIONS"})
    store.delete("doc-1")
    queries = [c["query"] for c in driver.calls]
    assert queries
    for q in queries:
        _assert_hydradb_cypher(q)
    assert any("DETACH DELETE" in q or "DELETE r" in q for q in queries)
    assert all(c["params"].get("rid") == "doc-1" for c in driver.calls)


def test_structured_query_and_schema_and_close():
    driver = FakeDriver(rows=[{"ok": 1}])
    store = _store(driver)
    rows = store.structured_query("MATCH (n:__Node__) RETURN n.li_id AS li_id", {"x": 1})
    assert rows == [{"ok": 1}]
    schema = store.get_schema()
    assert schema["store"] == "hydradb"
    text = store.get_schema_str()
    assert "HydraDB" in text
    assert "db.schema" not in text.lower()
    store.close()
    assert driver.closed


def test_injection_label_cannot_break_out():
    from llama_index.core.graph_stores.types import EntityNode
    from llamaindex.graph.adapters.hydradb_adapter import cypher_ident
    payload = "Person`) DETACH DELETE n //"
    assert cypher_ident(payload) == "Person_DETACH_DELETE_n"
    driver = FakeDriver()
    store = _store(driver)
    store.upsert_nodes([EntityNode(name="Ann", label=payload, properties={})])
    q = driver.calls[0]["query"]
    assert "DETACH DELETE" not in q
    assert "`" not in q
    _assert_hydradb_cypher(q)


# ── factory / labels / graph view / scope ────────────────────────────────────

def test_factory_dispatch_hydradb():
    from config import PropertyGraphType
    from llamaindex.graph.adapters.factory import create_graph_store
    driver = FakeDriver()
    with patch("neo4j.GraphDatabase.driver", return_value=driver):
        adapter = create_graph_store(PropertyGraphType.HYDRADB, {
            "url": "bolt://127.0.0.1:7687", "database": "default",
        })
    from llamaindex.graph.adapters.hydradb_adapter import LlamaIndexHydraDBAdapter, HydraDBPropertyGraphStore
    assert isinstance(adapter, LlamaIndexHydraDBAdapter)
    assert isinstance(adapter.get_li_store(), HydraDBPropertyGraphStore)


def test_langchain_factory_registers_hydradb():
    from langchain.graph.pg_store_adapters.factory import _ADAPTER_REGISTRY
    assert _ADAPTER_REGISTRY["hydradb"] == (".hydradb_adapter", "HydraDBAdapter")


def test_ingest_helper_label():
    from ingest._helpers import db_label
    assert db_label("hydradb") == "HydraDB"


def test_graph_view_hydradb_queries_are_typed():
    import graph_view

    class Store:
        def __init__(self):
            self.calls = []

        def get_schema(self, refresh=False):
            return {"relationship_types": ["WORKS_FOR"]}

        def structured_query(self, query, param_map=None):
            self.calls.append((query, param_map))
            return [{
                "a_id": "Ann", "a_name": "Ann", "a_labels": "PERSON",
                "b_id": "Acme", "b_name": "Acme", "b_labels": "ORG",
                "rel": "WORKS_FOR", "doc_id": "c:doc1",
                "r_doc_id": "c:doc1", "r_ref_doc_id": None,
            }]

    store = Store()
    system = SimpleNamespace(
        config=SimpleNamespace(pg_graph_db="hydradb"),
        graph_index=SimpleNamespace(property_graph_store=store),
        pg_adapter=SimpleNamespace(is_langchain=lambda: False),
    )
    g = graph_view.subgraph(system, ["c:doc1"])
    assert g["store"] == "hydradb"
    assert {n["id"] for n in g["nodes"]} == {"Ann", "Acme"}
    assert store.calls
    for query, params in store.calls:
        _assert_hydradb_cypher(query)
        assert "WORKS_FOR" in query
        assert "properties(" not in query
        assert "labels(" not in query
        assert params["doc_ids"] == ["c:doc1"]
    caps = graph_view.capabilities(system)
    assert caps["subgraph"] is True and caps["chunks"] is True


def test_scope_filter_hydradb_facts():
    from scope_filter import ScopedGraphRetriever

    class Store:
        def get_schema(self, refresh=False):
            return {"relationship_types": ["CREATED"]}

        def structured_query(self, query, param_map=None):
            assert "CREATED" in query
            assert "RETURN *" not in query
            return [{"subj": "Alfresco", "rel": "CREATED", "obj": "CMIS", "doc_id": "d1"}]

    system = SimpleNamespace(
        config=SimpleNamespace(pg_graph_db="hydradb"),
        graph_index=SimpleNamespace(property_graph_store=Store()),
        embed_model=SimpleNamespace(get_query_embedding=lambda q: [0.1, 0.2]),
    )
    facts = ScopedGraphRetriever(system, ["d1"])._hydradb_facts([0.1], "who created cmis")
    assert facts[0][0] == "Alfresco"
    nodes = ScopedGraphRetriever(system, ["d1"]).retrieve("who created cmis")
    assert nodes and "Alfresco -> CREATED -> CMIS" in nodes[0].node.text


def test_relation_mentions_does_not_wrap_hydradb():
    from llamaindex.graph.relation_mentions import add_relation_mentions
    store = _store()
    add_relation_mentions(store)
    assert getattr(store, "_fg_relation_mentions", False) is False
