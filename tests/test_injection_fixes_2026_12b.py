"""Regression tests: graph Q&A read-only check vs. the chains' query rewrites.

The Neo4j / Memgraph / ArcadeDB / Nebula chains replace ``graph.query`` with a
clean-up wrapper (ORDER BY / toLower / UNION fix-ups).  The read-only guard sat
in front of that wrapper, so it checked the model's text while the database got
the rewritten text.  A rewrite that deletes a comment's closing ``*/`` turned a
read into a write.  Each rebuild also stacked another wrapper on the last one.

Pure unit tests: no live backend, no databases; the model is FakeListChatModel.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "flexible-graphrag"))

from langchain.graph.retrievers.query_guard import (  # noqa: E402
    WriteQueryRefused,
    base_query,
    guard_graph,
    read_only_queries,
    write_reason,
)

pytestmark = pytest.mark.unit

PLAIN = "CREATE (:Marker)"
CONTROL = "/* zz.a */\nRETURN '*/ CREATE (:Marker) //'"
CRAFTED = "/* ORDER BY zz.a */\nRETURN '*/ CREATE (:Marker) //'"
NESTED = "/* ORDER ORDER BY zz.q,\nBY zz.a */\nRETURN '*/ CREATE (:Marker) //'"
# no "var." after ORDER BY, so only the syntax-error retry strips it
RETRY = "/* ORDER BY 1 */\nRETURN '*/ CREATE (:Marker) //'"


def _assert_nothing_written(sent):
    for q in sent:
        assert write_reason(q, "cypher") is None, f"a write reached the database: {q!r}"


# ------------------------------------------------------------ guard_graph / base_query

class PlainGraph:
    def __init__(self):
        self.ran = []

    def query(self, q, params=None):
        self.ran.append(q)
        return []


def test_guard_covers_a_query_function_installed_after_it():
    g = PlainGraph()
    guard_graph(g, "cypher")
    first = g.query
    guard_graph(g, "cypher")
    assert g.query is first  # same function: not wrapped twice

    # a chain rebuild installs a new wrapper over the original
    orig = base_query(g)
    g.query = lambda q, *a, **k: orig(q.replace("ORDER BY x", ""), *a, **k)
    guard_graph(g, "cypher")
    with read_only_queries():
        with pytest.raises(WriteQueryRefused):
            g.query("MATCH (n) DETACH DELETE n")
    assert g.ran == []


def test_base_query_is_saved_once():
    g = PlainGraph()
    orig = base_query(g)
    g.query = lambda q, *a, **k: orig(q)
    assert base_query(g) is orig


# ------------------------------------------------------------ Cypher chains

def _neo4j_graph_cls():
    try:
        from langchain_neo4j.graphs.graph_store import GraphStore
    except ImportError:
        pytest.skip("langchain_neo4j not installed")
    return GraphStore


def _community_graph_cls():
    try:
        from langchain_community.graphs.graph_store import GraphStore
    except ImportError:
        pytest.skip("langchain_community not installed")
    return GraphStore


def _fake_graph(base):
    class FakeGraph(base):
        def __init__(self, fail_on_order_by=False):
            self.ran = []
            self.fail_on_order_by = fail_on_order_by

        def query(self, q, params=None):
            if self.fail_on_order_by and "ORDER BY" in q.upper():
                raise RuntimeError("Neo.ClientError.Statement.SyntaxError: bad ORDER BY")
            self.ran.append(q)
            return [{"name": "alpha"}]

        @property
        def get_structured_schema(self):
            return {"node_props": {"Company": [{"property": "name", "type": "STRING"}]},
                    "rel_props": {}, "relationships": [], "metadata": {}}

        @property
        def get_schema(self):
            return "Node properties:\nCompany {name: STRING}"

        def refresh_schema(self):
            pass

        def add_graph_documents(self, *args, **kwargs):
            pass

    return FakeGraph


def _builders():
    from langchain.graph.retrievers.chains import _cypher
    return {
        "neo4j": (_cypher.build_cypher_neo4j, _neo4j_graph_cls),
        "memgraph": (_cypher.build_cypher_memgraph, _community_graph_cls),
        "arcadedb": (_cypher.build_cypher_arcadedb, _neo4j_graph_cls),
    }


def _retriever(store, graph, responses):
    """Build the chain + LCGraphQARetriever the way from_graph does (fixed chain type)."""
    pytest.importorskip("langchain_core")
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    from langchain.graph.retrievers.lc_graph_retriever import LCGraphQARetriever

    build, _ = _builders()[store]
    llm = FakeListChatModel(responses=responses)
    common = dict(llm=llm, graph=graph, verbose=False, return_intermediate_steps=False,
                  allow_dangerous_requests=True, config=None)
    chain = build(graph, llm, False, common)
    r = LCGraphQARetriever(chain=chain, graph=graph, include_intermediate=False)
    graph.ran.clear()  # the Memgraph builder reads the schema through graph.query
    return r, llm


@pytest.mark.parametrize("store", ["neo4j", "memgraph", "arcadedb"])
def test_clean_up_wrapper_checks_the_text_it_sends(store):
    build, base = _builders()[store]
    g = _fake_graph(base())()
    pytest.importorskip("langchain_core")
    from langchain_core.language_models.fake_chat_models import FakeListChatModel
    llm = FakeListChatModel(responses=["x"])
    build(g, llm, False, dict(llm=llm, graph=g, verbose=False, allow_dangerous_requests=True))
    g.ran.clear()
    # no guard_graph here: the wrapper itself refuses inside graph Q&A ...
    with read_only_queries():
        with pytest.raises(WriteQueryRefused):
            g.query(PLAIN)
    # ... and leaves ingest alone
    g.query("MERGE (n:Entity {id: $id})", {"id": "a"})
    assert g.ran == ["MERGE (n:Entity {id: $id})"]


@pytest.mark.parametrize("store", ["neo4j", "memgraph"])
def test_order_by_rewrite_cannot_open_a_comment(store):
    _, base = _builders()[store]
    g = _fake_graph(base())()
    r, _ = _retriever(store, g, [PLAIN, CONTROL, "answer", CRAFTED, "answer"])
    for _q in range(3):
        r.invoke("which companies are there?")
    _assert_nothing_written(g.ran)
    assert CONTROL in g.ran  # the harmless query still runs


@pytest.mark.parametrize("store", ["neo4j", "memgraph"])
def test_rebuilt_chains_do_not_stack(store):
    _, base = _builders()[store]
    g = _fake_graph(base())()
    for _ in range(3):  # every ingest rebuilds the retriever on the same graph object
        # a refused query gets no answer step, so only CONTROL is followed by one
        r, _llm = _retriever(store, g, [CRAFTED, NESTED, "answer", CONTROL, "answer"])
    assert getattr(g.query, "_fg_read_only_guard", None) == "cypher"
    assert base_query(g).__func__ is type(g).query
    for _q in range(3):
        r.invoke("which companies are there?")
    _assert_nothing_written(g.ran)
    # one clean-up layer: NESTED loses one ORDER BY (two stacked layers would strip
    # the second one too and open the comment); CONTROL is sent as written
    assert g.ran == ["/* ORDER\nBY zz.a */\nRETURN '*/ CREATE (:Marker) //'", CONTROL]


def test_neo4j_order_by_retry_is_checked():
    _, base = _builders()["neo4j"]
    g = _fake_graph(base())(fail_on_order_by=True)
    r, _ = _retriever("neo4j", g, [RETRY, "answer"])
    r.invoke("which companies are there?")
    _assert_nothing_written(g.ran)
    assert g.ran == []


# ------------------------------------------------------------ Nebula

def test_nebula_wrapper_checks_the_text_it_sends():
    pytest.importorskip("langchain_core")
    try:
        from langchain_community.graphs import NebulaGraph  # noqa: F401
    except ImportError:
        pytest.skip("langchain_community NebulaGraph not available")
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    from langchain.graph.retrievers.chains._nebula import build_cypher_nebula

    from langchain_community.graphs import NebulaGraph

    class FakeNebula(NebulaGraph):  # the chain only accepts a NebulaGraph
        def __init__(self):  # no connection
            pass

        def __del__(self):  # nothing to close
            pass

        schema = "Node properties: [{'tag': 'Company', 'properties': [('name', 'string')]}]"
        ran: list = []

        def query(self, q, params=None, *args, **kwargs):
            self.ran.append(q)
            return {}

        def get_schema(self):
            return self.schema

        @property
        def get_structured_schema(self):
            return {}

        def refresh_schema(self):
            pass

        def add_graph_documents(self, *args, **kwargs):
            pass

    g = FakeNebula()
    g.ran = []
    llm = FakeListChatModel(responses=["x"])
    try:
        build_cypher_nebula(g, llm, False, dict(llm=llm, graph=g, verbose=False,
                                                 allow_dangerous_requests=True))
    except Exception as exc:  # chain validation of the fake graph
        if not callable(getattr(g, "query", None)) or g.query.__name__ != "_nebula_logged_query":
            pytest.skip(f"Nebula chain did not build on a fake graph: {exc}")
    g.ran.clear()  # the builder reads relation labels through graph.query
    with read_only_queries():
        with pytest.raises(WriteQueryRefused):
            g.query("INSERT VERTEX Company(name) VALUES 'x':('x')")
    assert g.ran == []


# ------------------------------------------------------------ rejected generated query

def test_rejected_generated_query_is_one_warning(caplog):
    """A query the database can't parse (e.g. the model echoed Cypher as SPARQL) is a
    one-line warning, not an ERROR with a traceback."""
    pytest.importorskip("langchain_core")
    import asyncio
    import logging

    from langchain.graph.retrievers.lc_graph_retriever import LCGraphQARetriever
    from langchain.graph.retrievers.query_guard import GeneratedQueryFailed

    class Chain:
        graph_schema = None

        def invoke(self, inputs):
            raise GeneratedQueryFailed("GraphDB rejected the generated SPARQL (HTTP 400: MALFORMED QUERY)")

        async def ainvoke(self, inputs):
            return self.invoke(inputs)

    r = LCGraphQARetriever(chain=Chain(), graph=PlainGraph(), include_intermediate=False)
    with caplog.at_level(logging.DEBUG, logger="langchain.graph.retrievers.lc_graph_retriever"):
        assert r.invoke("q") == []
        assert asyncio.run(r.ainvoke("q")) == []
    warnings = [x for x in caplog.records if x.levelno == logging.WARNING]
    assert len(warnings) == 2 and "HTTP 400" in warnings[0].getMessage()
    assert not [x for x in caplog.records if x.levelno >= logging.ERROR]
    assert all(x.exc_info is None for x in warnings)
