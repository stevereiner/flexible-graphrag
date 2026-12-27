"""Regression tests for the reports of 27 December 2026, and the shared name clean-up.

- RDF converter: a name with a line starting with ``@prefix`` broke out of its literal
- Neptune RDF adapter: ``{|`` or ``<<`` in a name lost the document or added a triple
- LlamaIndex ArcadeDB store: relationship types and property names went into SQL unquoted
- adapters/graph/name_safety.py: names are cleaned once after extraction, for every store

Pure unit tests: no live backend, no databases, no LLM. The live counterpart, for every graph
store, is tests/integration/live_hostile_names.py.
"""
import asyncio
import logging
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "flexible-graphrag"))

from llama_index.core.graph_stores.types import (  # noqa: E402
    KG_NODES_KEY, KG_RELATIONS_KEY, ChunkNode, EntityNode, Relation,
)
from llama_index.core.schema import TextNode  # noqa: E402

from adapters.graph.name_safety import (  # noqa: E402
    clean_graph_documents, clean_key, clean_llama_nodes, clean_name, clean_properties, clean_type,
    install_name_guard,
)

pytestmark = pytest.mark.unit

HOSTILE = [
    "E` {id: 'x'}) CREATE (:Injected) //",
    "E'}) CREATE (:Injected) //",
    'E"}) CREATE (:Injected) //',
    "KNOWS\tFROM\t(SELECT\tFROM\tPERSON)\tTO\t(SELECT\tFROM\tPERSON)--",
    "role='overwritten'\tWHERE\tname='Alice'--",
    "x','y').sideEffect(__.V().drop()).property('z",
    "q$cypher$) AS (c agtype); DROP TABLE t; --",
    "a /* b */ c",
    "back\\slash\\",
    "line\nbreak\u2028end\x00",
    "```",
]


# ------------------------------------------------------------ the shared clean-up

@pytest.mark.parametrize("payload", HOSTILE)
def test_types_and_keys_keep_no_query_syntax(payload):
    assert "." not in clean_type(payload)
    for clean in (clean_type, clean_key):
        cleaned = clean(payload)
        assert re.fullmatch(r"[\w \-.:]+", cleaned)
        assert "--" not in cleaned
        assert clean(cleaned) == cleaned  # idempotent


@pytest.mark.parametrize("name", ["PERSON", "Programming Language", "WORKS_FOR", "co-founded", "company:Employee",
                                  "modified at", "Größe", "人物", "_node_content", "triplet_source_id"])
def test_ordinary_types_and_keys_are_unchanged(name):
    assert clean_type(name) == name and clean_key(name) == name


@pytest.mark.parametrize("name", ["O'Brien", "AT&T", "Project {| Blue", 'The "Big" Co', "C:\\dir", "a -- b", " x "])
def test_entity_names_are_content(name):
    assert clean_name(name) == name


def test_name_and_the_id_made_from_it_still_match():
    for name in ('a"\nb', '"\n"x', 'q\n"\u2028"'):
        assert EntityNode(name=clean_name(name), label="X").id == clean_name(EntityNode(name=name, label="X").id)


def test_crafted_key_cannot_replace_a_real_one():
    assert clean_properties({"ref_doc_id\n": "evil", "ref_doc_id": "real"}) == {"ref_doc_id": "real"}
    assert clean_properties({"a`": 1, "a'": 2}) == {"a_": 1}


def test_llama_extraction_is_cleaned_before_any_store():
    from process.kg_extractor import count_extracted_entities_and_relations

    entities = [EntityNode(name="Eve\n@prefix", label=p, properties={p: p}) for p in HOSTILE]
    relations = [Relation(label=p, source_id="Eve\n@prefix", target_id="Bob", properties={p: p}) for p in HOSTILE]
    node = TextNode(text="t", metadata={KG_NODES_KEY: entities, KG_RELATIONS_KEY: relations})
    assert count_extracted_entities_and_relations([node]) == (len(HOSTILE), len(HOSTILE))
    for item, payload in zip(node.metadata[KG_NODES_KEY] + node.metadata[KG_RELATIONS_KEY], HOSTILE * 2):
        assert re.fullmatch(r"[\w \-.:]+", item.label)
        assert item.properties[clean_key(payload)] == payload  # values stay as they are
    assert node.metadata[KG_RELATIONS_KEY][0].source_id == node.metadata[KG_NODES_KEY][0].id == "Eve @prefix"


def test_langchain_extraction_is_cleaned():
    pytest.importorskip("langchain_community")
    from langchain_community.graphs.graph_document import GraphDocument, Node, Relationship
    from langchain_core.documents import Document

    from langchain.process.kg_extractor_adapter import LangChainKGExtractorAdapter

    listed, endpoint = Node(id="Eve\nX", type=HOSTILE[0]), Node(id="Bob", type=HOSTILE[1])
    doc = GraphDocument(nodes=[listed], source=Document(page_content="t"), relationships=[
        Relationship(source=listed, target=endpoint, type=HOSTILE[3], properties={HOSTILE[4]: "v"})])

    class Transformer:
        async def aconvert_to_graph_documents(self, _):
            return [doc]

    extractor = object.__new__(LangChainKGExtractorAdapter)
    extractor._transformer = Transformer()
    (out,) = asyncio.run(extractor.aextract([Document(page_content="t")]))
    rel = out.relationships[0]
    assert out.nodes[0].id == rel.source.id == "Eve X"
    for name in (out.nodes[0].type, rel.target.type, rel.type, *rel.properties):
        assert re.fullmatch(r"[\w \-.:]+", name)


def test_cocoindex_extraction_is_cleaned():
    pytest.importorskip("cocoindex")
    from cocoindex_integration.functions.kg_extraction import _li_nodes_to_result

    node = TextNode(text="t", metadata={
        KG_NODES_KEY: [EntityNode(name="Eve\nX", label=HOSTILE[0])],
        KG_RELATIONS_KEY: [Relation(label=HOSTILE[3], source_id="Eve\nX", target_id="Bob")]})
    (triple,) = _li_nodes_to_result([node]).triples
    assert (triple.subject, triple.subject_type) == ("Eve X", clean_type(HOSTILE[0]))
    assert triple.predicate == clean_type(HOSTILE[3])


def test_every_llamaindex_store_gets_the_name_guard():
    from llamaindex.graph.pg_adapter import LlamaIndexPGAdapter

    written = []

    class SomeStore:
        def upsert_nodes(self, nodes):
            written.extend(nodes)

        def upsert_relations(self, relations):
            written.extend(relations)

    adapter = LlamaIndexPGAdapter(SomeStore())
    hostile = EntityNode(name="Eve", label=HOSTILE[0], properties={HOSTILE[4]: "v"})
    plain = EntityNode(name="Bob", label="PERSON", properties={"role": "x"})
    adapter.upsert_nodes([hostile, plain])
    adapter.upsert_relations([Relation(label=HOSTILE[3], source_id="Eve", target_id="Bob")])
    assert written[0].label == clean_type(HOSTILE[0]) and hostile.label == HOSTILE[0]  # a copy
    assert written[1] is plain
    assert written[2].label == clean_type(HOSTILE[3])
    install_name_guard(adapter.get_li_store())  # a second call does not stack
    written.clear()
    adapter.upsert_nodes([plain])
    assert written == [plain]


def test_neptune_llamaindex_labels_stay_inside_their_backticks():
    neptune = pytest.importorskip("llama_index.graph_stores.neptune.database_property_graph")
    statements = []
    store = object.__new__(neptune.NeptuneDatabasePropertyGraphStore)
    store.structured_query = lambda query, param_map=None: statements.append(query) or []
    install_name_guard(store)
    store.upsert_nodes([EntityNode(name="Eve", label=HOSTILE[0])])
    store.upsert_relations([Relation(label=HOSTILE[0], source_id="Eve", target_id="Bob")])
    assert len(statements) >= 2
    for statement in statements:
        assert "CREATE" not in re.sub(r"`[^`]*`", "", statement).replace("ON CREATE SET", "")


# ------------------------------------------------------------ ArcadeDB (LlamaIndex)

def _arcadedb_store():
    arcadedb = pytest.importorskip("llama_index.graph_stores.arcadedb")
    from llamaindex.graph.adapters.arcadedb_adapter import _install_sql_injection_guard

    statements = []

    class Database:
        def query(self, language, statement, **_):
            statements.append(statement)
            return [{"@rid": "#1:1"}]

    store = object.__new__(arcadedb.ArcadeDBPropertyGraphStore)
    store._db = Database()
    store._discovered_vertex_types, store._discovered_edge_types = {"PERSON"}, set()
    store._known_properties, store.mode = set(), "remote"
    store._get_all_vertex_types = lambda *a, **k: ["PERSON"]
    _install_sql_injection_guard(store)
    return store, statements


def _outside_quotes(statement):
    return re.sub(r"`[^`]*`|'(?:[^'\\]|\\.)*'", "Q", statement)


@pytest.mark.parametrize("payload", HOSTILE)
def test_arcadedb_sql_has_no_document_text_outside_quotes(payload):
    store, statements = _arcadedb_store()
    store.upsert_nodes([EntityNode(name="Dave", label="PERSON", properties={payload: "v"})])
    store.upsert_relations([Relation(label=payload, source_id="Dave", target_id="Bob", properties={payload: "v"})])
    writes = [_outside_quotes(s) for s in statements if not s.startswith("SELECT")]
    assert any(s.startswith("CREATE EDGE ") and " FROM #1:1 TO #1:1 " in s for s in writes)
    assert any(s.startswith("UPDATE PERSON SET ") for s in writes)
    for statement in writes:
        assert "--" not in statement and "`" not in statement and "/*" not in statement
        assert not {"SELECT", "overwritten", "Injected"} & set(re.findall(r"\w+", statement))  # as words of their own
        assert statement.count(" WHERE ") <= 1


def test_arcadedb_ordinary_names_are_written_as_before():
    store, statements = _arcadedb_store()
    store.upsert_nodes([EntityNode(name="Dave", label="PERSON", properties={"role": "clerk", "modified at": "x"})])
    store.upsert_relations([Relation(label="WORKS_AT", source_id="Dave", target_id="Bob", properties={"since": "1"})])
    text = "\n".join(statements)
    assert "role = 'clerk'" in text and "`modified at` = 'x'" in text
    assert "CREATE EDGE WORKS_AT FROM #1:1 TO #1:1 IF NOT EXISTS SET since = '1'" in text


def test_arcadedb_skips_an_empty_relationship_type():
    store, statements = _arcadedb_store()
    store.upsert_relations([Relation(label=" ", source_id="a", target_id="b")])
    assert not [s for s in statements if s.startswith("CREATE")]


def test_arcadedb_entity_with_a_quote_is_found_by_its_relationships():
    from llamaindex.graph.pg_adapter import key_entities_by_id
    store, statements = _arcadedb_store()
    key_entities_by_id(store)
    rock, bob = EntityNode(name='Dwayne "Rock" Johnson', label="PERSON"), EntityNode(name="Bob", label="PERSON")
    store.upsert_nodes([rock, bob])
    store.upsert_relations([Relation(label="KNOWS", source_id=rock.id, target_id=bob.id)])
    assert [s for s in statements if s.startswith("UPDATE") and s.endswith("WHERE name = 'Dwayne  Rock  Johnson'")]
    assert [s for s in statements if s.startswith("SELECT @rid") and "name = 'Dwayne  Rock  Johnson'" in s]
    assert rock.name == 'Dwayne "Rock" Johnson'  # the caller's node is not changed


@pytest.mark.parametrize("structured", [True, False])
def test_ladybug_entity_with_a_quote_keeps_its_relationships_and_name(tmp_path, monkeypatch, structured):
    pytest.importorskip("ladybug")
    pytest.importorskip("llama_index.graph_stores.ladybug")
    from llama_index.core.embeddings import MockEmbedding
    from llamaindex.graph.adapters.ladybug_adapter import LlamaIndexLadybugAdapter
    monkeypatch.setattr(LlamaIndexLadybugAdapter, "_build_embed_model", staticmethod(lambda *a: MockEmbedding(8)))
    monkeypatch.setattr(LlamaIndexLadybugAdapter, "_resolve_schema",
                        staticmethod(lambda *a: [("PERSON", "KNOWS", "PERSON")] if structured else None))
    adapter = LlamaIndexLadybugAdapter({"db_dir": str(tmp_path), "use_vector_index": False,
                                        "has_structured_schema": structured})
    rock, bob = EntityNode(name='Dwayne "Rock" Johnson', label="PERSON"), EntityNode(name="Bob", label="PERSON")
    for _ in range(2):  # an entity ingested again stays one entity
        adapter.upsert_nodes([rock, bob])
        adapter.upsert_relations([Relation(label="KNOWS", source_id=rock.id, target_id=bob.id)])
    found = adapter.connection.execute("MATCH (a)-[r]->(b) RETURN a.name, b.name").get_all()
    assert found == [['Dwayne "Rock" Johnson', "Bob"]]
    assert [n.name for n in adapter.get(ids=[rock.id])] == ['Dwayne "Rock" Johnson']


# ------------------------------------------------------------ RDF

ox = pytest.importorskip("pyoxigraph")
NAMES = ["Dave", "Dave\nSmith", "Dave\n@prefix Smith", "Dave\n@base x", "a\n\n@prefix x\n", "Dave\u2028Smith",
         "Dave\x0cSmith", "Project {| Blue", "a {| b |} c", "Dave << Junior >> Smith", 'q" . <urn:evil> <urn:p> 1 . "',
         "Dave <urn:evil> <urn:p> <urn:o> . {| Smith"]
BREAKOUT = ("Dave\n@prefix x", " . <urn:evil> <urn:p> 'v' . <urn:x>\n@prefix y")


def _turtle(first, second, syntax, langchain=False):
    from rdf.kg_to_rdf_converter import KGToRDFConverter

    converter = KGToRDFConverter()
    if langchain:
        a, b = (SimpleNamespace(id=n, type="PERSON", properties={}) for n in (first, second))
        rel = SimpleNamespace(source=a, target=b, type="KNOWS", properties={"since": "x"})
        source = SimpleNamespace(metadata={"ref_doc_id": "d"}, page_content="t")
        return converter.convert_lc_docs([SimpleNamespace(nodes=[a, b], relationships=[rel], source=source)],
                                         annotation_syntax=syntax)[1]
    a, b = EntityNode(name=first, label="PERSON"), EntityNode(name=second, label="PERSON")
    rel = Relation(label="KNOWS", source_id=a.id, target_id=b.id, properties={"since": "x"})
    node = TextNode(text="t", metadata={"ref_doc_id": "d", KG_NODES_KEY: [a, b], KG_RELATIONS_KEY: [rel]})
    return converter.convert([node], annotation_syntax=syntax)[1]


def _labels(store):
    return {q.object.value for q in store if q.predicate.value.endswith("#label")}


def _no_injected_triple(store):
    return not [q for q in store if getattr(q.subject, "value", "") == "urn:evil"]


@pytest.mark.parametrize("langchain", [False, True], ids=["llamaindex", "langchain"])
@pytest.mark.parametrize("syntax", ["rdf_1.2", "rdf_star", "flat"])
@pytest.mark.parametrize("names", [(n, "Eve") for n in NAMES] + [BREAKOUT])
def test_rdf_names_stay_in_their_literals(names, syntax, langchain):
    def load(first, second):
        store = ox.Store()
        store.load(_turtle(first, second, syntax, langchain).encode(), format=ox.RdfFormat.TURTLE)
        return store

    store = load(*names)
    assert _labels(store) == set(names)
    assert len(store) == len(load("Dave", "Eve"))
    assert _no_injected_triple(store)


def _neptune():
    pytest.importorskip("langchain_aws")
    from langchain.graph.rdf_store_adapters.neptune_rdf_adapter import NeptuneRDFAdapter

    store = ox.Store()
    adapter = object.__new__(NeptuneRDFAdapter)
    adapter.logger, adapter.s3_bucket, adapter._sparql_update = logging.getLogger("neptune"), None, store.update
    return adapter, store


@pytest.mark.parametrize("syntax", ["rdf_1.2", "rdf_star"])
@pytest.mark.parametrize("names", [(n, "Eve") for n in NAMES] + [BREAKOUT])
def test_neptune_stores_the_plain_triples_only(names, syntax):
    adapter, store = _neptune()
    adapter.store_rdf_annotations(_turtle(*names, syntax), graph_uri="urn:g")
    assert _labels(store) == set(names)
    assert _no_injected_triple(store)
    # per entity: type, label, document stamp; plus the relation, and nothing of its annotation
    assert len(store) == 7
    assert not [q for q in store if "reifies" in q.predicate.value or q.predicate.value.endswith("since")]


def test_neptune_stores_nothing_from_turtle_it_cannot_parse():
    adapter, store = _neptune()
    with pytest.raises(Exception):
        adapter.store_rdf_annotations("<urn:evil> <urn:p> <urn:o> .\n not turtle {|")
    assert len(store) == 0


def test_nebula_property_name_has_no_dot():
    """NebulaGraph rejects a "." in a property name, even in backticks, and the entity was lost."""
    from llamaindex.graph.adapters.nebula_adapter import ngql_key
    assert ngql_key("modified.at") == "modified_at"


def test_nebula_adds_a_property_name_to_entities_and_relationships():
    """A name already added for entities was never added for relationships, so those were lost."""
    from llamaindex.graph.adapters.nebula_adapter import _install_dynamic_schema_patch
    altered = []

    def execute_parameter(query, params):
        if query.startswith("ALTER"):
            altered.append(query.split(" ADD")[0])
        return SimpleNamespace(row_size=lambda: 1,
                               row_values=lambda row: [SimpleNamespace(cast=lambda: "label")])

    def structured_query(query, param_map=None):
        target = "ALTER EDGE `Relation__`" if "INSERT EDGE" in query else "ALTER TAG `Props__`"
        if target not in altered:
            raise Exception("SemanticError: Unknown column `since' in schema")

    store = SimpleNamespace(_client=SimpleNamespace(execute_parameter=execute_parameter),
                            structured_query=structured_query)
    _install_dynamic_schema_patch(store)
    with patch("time.sleep"):
        store.structured_query('INSERT VERTEX Props__ (`since`) VALUES "a":($kv_0);', param_map={"kv_0": "v"})
        store.structured_query('INSERT EDGE `Relation__` (`label`,`since`) VALUES "a"->"b":("R",$kv_0);',
                               param_map={"kv_0": "v"})
    assert altered == ["ALTER TAG `Props__`", "ALTER EDGE `Relation__`"]
