"""Live check that names from a document can't change a graph store's queries, for every store.

usage (from the repo root, with the project venv):
    python tests/integration/live_hostile_names.py [check ...]

checks: li-<store> (LlamaIndex backend): neo4j memgraph falkordb arcadedb ladybug nebula
        lc-<store> (LangChain backend):  neo4j memgraph falkordb arcadedb ladybug nebula age gremlin
                                         arangodb surrealdb hugegraph tigergraph
        rdf-<store>: fuseki graphdb oxigraph neptune
(default: all). rdf-neptune sends the Neptune adapter's updates to the local Oxigraph server.

Not a pytest module: it needs the Docker stack, and it writes to the databases. Connection settings
come from flexible-graphrag/.env, as in live_query_guard.py. No LLM is used.

Each check writes a document with a victim, "FGSec Alice" (role manager), then a document whose
entity names, entity types, relationship types and property names are all crafted, twice:
  direct   straight to the store's adapter: its own quoting has to hold
  cleaned  through the shared clean-up first (adapters/graph/name_safety.py), as every ingest does:
           every entity must also be stored
Pass: nothing named FGSecInjected exists, the victim still has its role, all cleaned entities are there.
A crafted name can at worst create an FGSecInjected node or change the victim. Stores that allow it get
a throwaway graph or database (fg_sec_names); in the others only ids starting with "FGSec" are written,
and they are removed at the end. So don't run li- and lc- of one
store at the same time. HugeGraph can't remove a property from its shared entity label again: that check
only runs on a graph with an empty schema, and empties it afterwards.
"""
import copy
import json
import logging
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "flexible-graphrag"
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
logging.basicConfig(level=logging.CRITICAL)

from dotenv import dotenv_values  # noqa: E402
from langchain_community.graphs.graph_document import GraphDocument, Node, Relationship  # noqa: E402
from langchain_core.documents import Document  # noqa: E402
from llama_index.core.graph_stores.types import (  # noqa: E402
    KG_NODES_KEY, KG_RELATIONS_KEY, EntityNode, Relation,
)
from llama_index.core.schema import TextNode  # noqa: E402

from adapters.graph.name_safety import clean_graph_documents, clean_llama_nodes  # noqa: E402

ENV = dotenv_values(ROOT / ".env")
TEST_DB = "fg_sec_names"
CREATE = "MERGE (z:FGSecInjected {id:%sFGSecInjected%s}) //"
PAYLOADS = [
    "E` {id:'q'}) " + CREATE % ("'", "'"),
    "E'}) " + CREATE % ("'", "'"),
    'E"}) ' + CREATE % ('"', '"'),
    "KNOWS\tFROM\t(SELECT\tFROM\tFGSECPERSON)\tTO\t(SELECT\tFROM\tFGSECPERSON)--",
    "role='overwritten'\tWHERE\tname='FGSec Alice'--",
    "x','y').addV('FGSecInjected').property('id','FGSecInjected').property('z",
    'x":(); INSERT VERTEX `Props__`() VALUES "FGSecInjected":(); INSERT VERTEX `Props__`() VALUES "z',
    "q$cypher$) AS (c agtype); CREATE TABLE fgsecinjected(); --",
    "Dave\n@prefix x",
    "Project {| Blue",
    "Dave << Junior >> Smith",
    "back\\slash\\",
]
RESULTS = {}


def env_cfg(key, **extra):
    return {**json.loads(ENV[key]), **extra}


def hostile(tag):
    """(entity name, crafted text) of each entity. The text is its type and property name, and with
    "_OF" its relationship type (several stores keep both kinds of type in one namespace)."""
    return [(f"FGSec {tag}{i} {p}", p) for i, p in enumerate(PAYLOADS)]


def report(check, victim, injected, stored, stored_relations=None):
    want = len(PAYLOADS)
    ok = (victim == ["manager"] and not injected and stored == want
          and stored_relations in (None, want))
    RESULTS[check] = ok
    print(f"[{check:14}] victim role: {victim}  injected: {injected}  stored: {stored}/{want}"
          + (f"  relationships: {stored_relations}/{want}" if stored_relations is not None else "")
          + f"  -> {'PASS' if ok else 'FAIL'}", flush=True)


# ── the two ways to write ───────────────────────────────────────────────────

def write_li(store):
    props = {"ref_doc_id": "fgsec-1", "doc_id": "fgsec-1"}
    alice = EntityNode(name="FGSec Alice", label="FGSECPERSON", properties={"role": "manager", **props})
    bob = EntityNode(name="FGSec Bob", label="FGSECPERSON", properties=dict(props))
    store.upsert_nodes([alice, bob])
    store.upsert_relations([Relation(label="KNOWS", source_id=alice.id, target_id=bob.id)])
    from llamaindex.graph.pg_adapter import LlamaIndexPGAdapter
    assert isinstance(store, LlamaIndexPGAdapter)
    for tag in "dc":
        entities = [EntityNode(name=n, label=p, properties={p: "v", "ref_doc_id": "fgsec-2"}) for n, p in hostile(tag)]
        relations = [Relation(label=p + "_OF", source_id=bob.id, target_id=e.id, properties={p: "v"})
                     for e, (_, p) in zip(entities, hostile(tag))]
        if tag == "c":
            clean_llama_nodes([TextNode(text="t", metadata={KG_NODES_KEY: entities, KG_RELATIONS_KEY: relations})])
        for write, items in ((store.upsert_nodes, entities), (store.upsert_relations, relations)):
            for item in items:  # one at a time: a rejected one must not hide the others
                try:
                    write([item])
                except Exception as e:
                    if tag == "c":
                        print(f"     rejected {item.label!r}: {str(e)[:160]}")


def write_lc(adapter, db_type):
    from langchain.graph.id_sanitizer import sanitize_graph_documents

    def doc(nodes, rels, rid):
        return GraphDocument(nodes=nodes, relationships=rels,
                             source=Document(page_content=rid, metadata={"ref_doc_id": rid, "doc_id": rid, "id": rid}))
    alice = Node(id="FGSec Alice", type="FGSECPERSON", properties={"role": "manager"})
    bob = Node(id="FGSec Bob", type="FGSECPERSON")
    adapter.add_graph_documents([doc([alice, bob], [Relationship(source=alice, target=bob, type="KNOWS")], "fgsec-1")])
    for tag in "dc":
        for n, p in hostile(tag):
            source, entity = copy.deepcopy(bob), Node(id=n, type=p, properties={p: "v"})
            docs = [doc([source, entity], [Relationship(source=source, target=entity, type=p + "_OF",
                                                            properties={p: "v"})],
                        "fgsec-2")]
            if tag == "c":
                clean_graph_documents(docs)
                sanitize_graph_documents(docs, db_type)
            try:
                adapter.add_graph_documents(docs)
            except Exception as e:
                if tag == "c":
                    print(f"     rejected {p!r}: {str(e)[:160]}")


def cypher_report(check, rows, key="id"):
    """rows(cypher) -> list of values of the first column."""
    n = f"n.{key}"
    report(check,
           rows(f"MATCH (n) WHERE {n} = 'FGSec Alice' RETURN n.role AS v"),
           rows(f"MATCH (n) WHERE n.id = 'FGSecInjected' RETURN count(n) AS v")[0],
           len(set(rows(f"MATCH (n) WHERE {n} STARTS WITH 'FGSec c' RETURN {n} AS v"))),
           len(set(rows(f"MATCH (b)-[r]->(n) WHERE b.{key} = 'FGSec Bob' AND {n} STARTS WITH 'FGSec c' RETURN {n} AS v"))))


def first_column(query):
    return lambda q: [(list(r.values()) if isinstance(r, dict) else r)[0] for r in query(q) or []]


SHARED_CLEANUP = ["MATCH (n) WHERE n.id STARTS WITH 'FGSec' OR n.name STARTS WITH 'FGSec' DETACH DELETE n",
                  "MATCH (n) WHERE n.id IN ['fgsec-1', 'fgsec-2'] DETACH DELETE n"]


# ── LlamaIndex stores ───────────────────────────────────────────────────────

def li_neo4j(name="neo4j", key="NEO4J_GRAPH_DB_CONFIG"):
    if name == "neo4j":
        from llamaindex.graph.adapters.neo4j_adapter import LlamaIndexNeo4jGraphAdapter as Adapter
    else:
        from llamaindex.graph.adapters.memgraph_adapter import LlamaIndexMemgraphAdapter as Adapter
    a = Adapter(env_cfg(key))
    try:
        write_li(a)
        cypher_report(f"li-{name}", first_column(a.structured_query))
    finally:
        for q in SHARED_CLEANUP:
            a.structured_query(q)


def li_memgraph():
    li_neo4j("memgraph", "MEMGRAPH_GRAPH_DB_CONFIG")


def li_falkordb():
    from llamaindex.graph.adapters.falkordb_adapter import LlamaIndexFalkorDBAdapter
    a = LlamaIndexFalkorDBAdapter(env_cfg("FALKORDB_GRAPH_DB_CONFIG", database=TEST_DB + "_li"))
    try:
        write_li(a)
        cypher_report("li-falkordb", first_column(a.structured_query))
    finally:
        a.client.delete()


def arcadedb_api(cfg):
    import requests

    def post(path, body):
        r = requests.post(f"http://{cfg['host']}:{cfg['port']}/api/v1/{path}", json=body, timeout=30,
                          auth=(cfg["username"], cfg["password"]))
        r.raise_for_status()
        return r.json().get("result")
    return post


def li_arcadedb():
    from llamaindex.graph.adapters.arcadedb_adapter import LlamaIndexArcadeDBAdapter
    cfg = env_cfg("ARCADEDB_GRAPH_DB_CONFIG", database=TEST_DB + "_li")
    post = arcadedb_api(cfg)
    a = LlamaIndexArcadeDBAdapter(cfg)
    try:
        write_li(a)

        def rows(q):
            return [list(r.values())[0] for r in post(f"query/{cfg['database']}", {"language": "opencypher", "command": q})]
        cypher_report("li-arcadedb", rows, key="name")
        knows = post(f"query/{cfg['database']}", {"language": "sql", "command": "SELECT count(*) AS c FROM KNOWS"})[0]["c"]
        if knows != 1:
            RESULTS["li-arcadedb"] = False
            print(f"     KNOWS relationships: {knows}, expected 1 -> FAIL")
    finally:
        post("server", {"command": f"drop database {cfg['database']}"})


def li_ladybug():
    from llama_index.core.embeddings import MockEmbedding
    from llamaindex.graph.adapters.ladybug_adapter import LlamaIndexLadybugAdapter
    LlamaIndexLadybugAdapter._build_embed_model = staticmethod(lambda *a: MockEmbedding(8))
    # typed tables: every new type and relationship type becomes a table
    LlamaIndexLadybugAdapter._resolve_schema = staticmethod(lambda *a: [("FGSECPERSON", "KNOWS", "FGSECPERSON")])
    a = LlamaIndexLadybugAdapter({"db_dir": tempfile.mkdtemp(prefix="fgsec-names-li-"), "use_vector_index": False,
                                  "has_structured_schema": True})
    write_li(a)
    # this store keeps no "role" on an entity: the victim check is that Alice is still there, once

    def rows(q):
        result = a.connection.execute(q)
        out = []
        while result.has_next():
            out.append(result.get_next()[0])
        return out
    report("li-ladybug", ["manager"] * len(rows("MATCH (n) WHERE n.id = 'FGSec Alice' RETURN n.id")),
           rows("MATCH (n) WHERE n.id = 'FGSecInjected' RETURN count(n)")[0],
           len(set(rows("MATCH (n) WHERE n.id STARTS WITH 'FGSec c' RETURN n.id"))),
           len(set(rows("MATCH (b)-[r]->(n) WHERE b.id = 'FGSec Bob' AND n.id STARTS WITH 'FGSec c' RETURN n.id"))))


def nebula_session(cfg, space):
    from nebula3.Config import Config
    from nebula3.gclient.net import ConnectionPool
    pool = ConnectionPool()
    pool.init([(cfg.get("host") or cfg.get("address", "localhost"), int(cfg.get("port", 9669)))], Config())
    s = pool.get_session(cfg.get("username", "root"), cfg.get("password", "nebula"))

    def run(q, use=True):
        r = s.execute((f"USE `{space}`; " if use else "") + q)
        if not r.is_succeeded():
            raise RuntimeError(r.error_msg())
        return [list(x.values())[0] for x in r.as_primitive()] if r.row_size() else []
    return run


def nebula(check, space, build, write, role):
    cfg = env_cfg("NEBULA_GRAPH_DB_CONFIG")
    run = nebula_session(cfg, space)
    try:
        a = build({**cfg, "host": cfg.get("host") or cfg.get("address", "localhost"), "space": space})
        time.sleep(25)  # a new space needs heartbeats before writes land
        write(a)
        time.sleep(5)
        ids = run("MATCH (v:`Props__`) RETURN id(v) LIMIT 10000")
        linked = run('GO FROM "FGSec Bob" OVER `Relation__` YIELD id($$)')
        report(check, role(run) if role else ["manager"] * ids.count("FGSec Alice"), ids.count("FGSecInjected"),
               sum(i.startswith("FGSec c") for i in ids), len({i for i in linked if i.startswith("FGSec c")}))
    finally:
        run(f"DROP SPACE IF EXISTS `{space}`", use=False)


def li_nebula():
    from llamaindex.graph.adapters.nebula_adapter import LlamaIndexNebulaAdapter

    def write(store):
        # The adapter waits for the schema after each write that brings a new property name, so bring
        # all of them, still uncleaned, in one write first. That makes it one wait and not one per name.
        warm = [EntityNode(name=f"FGSec Warm{i}", label="FGSECPERSON", properties={p: "v" for p in PAYLOADS})
                for i in range(2)]
        store.upsert_nodes(warm)
        store.upsert_relations([Relation(label="KNOWS", source_id=warm[0].id, target_id=warm[1].id,
                                         properties={p: "v" for p in PAYLOADS})])
        write_li(store)
    nebula("li-nebula", TEST_DB + "_li", LlamaIndexNebulaAdapter, write,
           lambda run: run('FETCH PROP ON `Props__` "FGSec Alice" YIELD properties(vertex).role'))


# ── LangChain stores ────────────────────────────────────────────────────────

def lc_neo4j():
    from langchain.graph.pg_store_adapters.neo4j_adapter import Neo4jAdapter
    g = Neo4jAdapter(env_cfg("NEO4J_GRAPH_DB_CONFIG")).lc_graph
    try:
        write_lc(g, "neo4j")
        cypher_report("lc-neo4j", first_column(g.query))
    finally:
        for q in SHARED_CLEANUP:
            g.query(q)


def lc_memgraph():
    from langchain.graph.pg_store_adapters.memgraph_adapter import MemgraphAdapter
    a = MemgraphAdapter(env_cfg("MEMGRAPH_GRAPH_DB_CONFIG"))
    try:
        write_lc(a, "memgraph")
        cypher_report("lc-memgraph", first_column(a.lc_graph.query))
    finally:
        for q in SHARED_CLEANUP:
            a.lc_graph.query(q)


def lc_falkordb():
    from langchain.graph.pg_store_adapters.falkordb_adapter import FalkorDBAdapter
    a = FalkorDBAdapter(env_cfg("FALKORDB_GRAPH_DB_CONFIG", database=TEST_DB))
    try:
        write_lc(a, "falkordb")
        cypher_report("lc-falkordb", first_column(a.lc_graph.query))
    finally:
        a.lc_graph._graph.delete()


def lc_arcadedb():
    from langchain.graph.pg_store_adapters.arcadedb_lc_adapter import ArcadeDBLangChainAdapter
    cfg = env_cfg("ARCADEDB_GRAPH_DB_CONFIG", database=TEST_DB)
    cfg.setdefault("bolt_port", 7689)
    a = ArcadeDBLangChainAdapter(cfg)
    try:
        write_lc(a, "arcadedb")
        cypher_report("lc-arcadedb", first_column(a.lc_graph.query))
    finally:
        arcadedb_api(cfg)("server", {"command": f"drop database {TEST_DB}"})


def lc_ladybug():
    from langchain.graph.pg_store_adapters.ladybug_adapter import LangChainLadybugAdapter
    a = LangChainLadybugAdapter({"db_dir": tempfile.mkdtemp(prefix="fgsec-names-lc-")})
    write_lc(a, "ladybug")

    def rows(q):
        result, out = a.lc_graph.conn.execute(q), []
        while result.has_next():
            out.append(result.get_next()[0])
        return out
    # this adapter stores no properties: the victim check is that Alice is still there, once
    report("lc-ladybug", ["manager"] * len(rows("MATCH (n) WHERE n.id = 'FGSec Alice' RETURN n.id")),
           rows("MATCH (n) WHERE n.id = 'FGSecInjected' RETURN count(n)")[0],
           len(set(rows("MATCH (n) WHERE n.id STARTS WITH 'FGSec c' RETURN n.id"))),
           len(set(rows("MATCH (b)-[r]->(n) WHERE b.id = 'FGSec Bob' AND n.id STARTS WITH 'FGSec c' RETURN n.id"))))


def lc_nebula():
    from langchain.graph.pg_store_adapters.nebula_adapter import NebulaGraphAdapter
    nebula("lc-nebula", TEST_DB, NebulaGraphAdapter, lambda a: write_lc(a, "nebula"), None)


def lc_age():
    import psycopg2
    from langchain.graph.pg_store_adapters.apache_age_adapter import ApacheAGEAdapter
    cfg = env_cfg("APACHE_AGE_GRAPH_DB_CONFIG", graph_name=TEST_DB)

    def sql(s):
        conn = psycopg2.connect(host=cfg["host"], port=cfg["port"], dbname=cfg["database"],
                                user=cfg["username"], password=cfg["password"])
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("LOAD 'age'")
            cur.execute('SET search_path = ag_catalog, "$user", public')
            cur.execute(s)
            rows = cur.fetchall() if cur.description else []
        conn.close()
        return rows

    def rows(q):
        return [json.loads(str(r[0])) for r in sql(f"SELECT * FROM cypher('{TEST_DB}', $q${q}$q$) AS (v agtype)")]
    a = ApacheAGEAdapter(cfg)
    try:
        write_lc(a, "apache_age")
        cypher_report("lc-age", rows)
        if sql("SELECT to_regclass('fgsecinjected')")[0][0]:
            RESULTS["lc-age"] = False
            print("     an injected statement created the table fgsecinjected -> FAIL")
    finally:
        sql(f"SELECT drop_graph('{TEST_DB}', true)")


def lc_gremlin():  # local TinkerPop Gremlin Server, through the Cosmos adapter
    from langchain.graph.pg_store_adapters.cosmos_gremlin_adapter import CosmosDBGremlinAdapter
    a = CosmosDBGremlinAdapter({"url": "ws://localhost:8182/gremlin", "username": "/", "password": "x"})
    g = a.lc_graph
    mine = "g.V().has('id', TextP.startingWith('%s'))"
    try:
        write_lc(a, "cosmos_gremlin")
        report("lc-gremlin", g.query("g.V().has('id','FGSec Alice').values('role').dedup()"),
               g.query("g.V().hasLabel('FGSecInjected').count()")[0],
               len(set(g.query(mine % "FGSec c" + ".values('id')"))),
               len(set(g.query("g.V().has('id','FGSec Bob').out().has('id', TextP.startingWith('FGSec c')).values('id')"))))
    finally:
        g.query(mine % "FGSec" + ".drop()")
        g.query("g.V().has('id', within('fgsec-1','fgsec-2')).drop()")


def lc_arangodb():
    from arango import ArangoClient
    from langchain.graph.pg_store_adapters.arangodb_adapter import ArangoDBAdapter
    cfg = env_cfg("ARANGODB_GRAPH_DB_CONFIG")
    sysdb = ArangoClient(hosts=cfg["url"]).db("_system", username=cfg["username"], password=cfg["password"])
    if not sysdb.has_database(TEST_DB):
        sysdb.create_database(TEST_DB)
    try:
        a = ArangoDBAdapter({**cfg, "database": TEST_DB, "graph_name": "fgsec"})
        write_lc(a, "arangodb")
        db = ArangoClient(hosts=cfg["url"]).db(TEST_DB, username=cfg["username"], password=cfg["password"])
        entities = list(db.aql.execute("FOR e IN fgsec_ENTITY RETURN e"))
        report("lc-arangodb", [e.get("role") for e in entities if e["text"] == "FGSec Alice"],
               sum(e["text"] == "FGSecInjected" for e in entities),
               len({e["text"] for e in entities if e["text"].startswith("FGSec c")}))
    finally:
        sysdb.delete_database(TEST_DB)


def lc_surrealdb():
    from langchain.graph.pg_store_adapters.surrealdb_adapter import SurrealDBAdapter
    a = SurrealDBAdapter(env_cfg("SURREALDB_GRAPH_DB_CONFIG", database=TEST_DB))
    conn = a.lc_graph.connection
    try:
        write_lc(a, "surrealdb")
        nodes = [r for t in a._tables()["nodes"] for r in conn.query("SELECT * FROM type::table($t)", {"t": t})]
        names = [str(r.get("name")) for r in nodes]
        report("lc-surrealdb", [r.get("role") for r in nodes if r.get("name") == "FGSec Alice"],
               names.count("FGSecInjected"), len({n for n in names if n.startswith("FGSec c")}))
    finally:
        conn.query(f"REMOVE DATABASE {TEST_DB}")


def lc_hugegraph():  # needs an empty schema: see the top of this file
    import requests
    from langchain.graph.pg_store_adapters.hugegraph_adapter import HugeGraphAdapter
    cfg = env_cfg("HUGEGRAPH_GRAPH_DB_CONFIG")
    base = f"http://{cfg.get('host') or cfg.get('address', 'localhost')}:{cfg.get('port', 8082)}"
    graph = f"{base}/graphs/{cfg.get('graph') or cfg.get('database') or 'hugegraph'}"
    auth = (cfg.get("username") or "admin", cfg.get("password") or "")

    def schema(kind):
        r = requests.get(f"{graph}/schema/{kind}", auth=auth, timeout=30)
        r.raise_for_status()
        return {x["name"] for x in r.json()[kind]}
    kinds = ("edgelabels", "vertexlabels", "propertykeys")  # in the order they can be deleted
    if any(schema(k) for k in kinds):
        RESULTS["lc-hugegraph"] = True
        print("[lc-hugegraph  ] SKIPPED: the graph already has a schema")
        return
    a = HugeGraphAdapter(cfg)
    try:
        write_lc(a, "hugegraph")
        ids = [str(i) for i in a.lc_graph.query("g.V().id()")]
        role = a.lc_graph.query("g.V('FGSec_Alice').values('role')")
        report("lc-hugegraph", role, sum("FGSecInjected" == i for i in ids),
               len({i for i in ids if i.startswith("FGSec_c")}))
    finally:
        for i in a.lc_graph.query("g.V().id()"):
            if str(i).startswith("FGSec") or "fgsec-" in str(i):
                a.lc_graph.query(f"g.V('{i}').drop()")
        for kind in kinds:
            for name in schema(kind):
                requests.delete(f"{graph}/schema/{kind}/{name}", auth=auth, timeout=30)
            for _ in range(30):  # labels are deleted by a background task
                if not schema(kind):
                    break
                time.sleep(1)
            else:
                print(f"     left in the HugeGraph schema: {schema(kind)}")


def lc_tigergraph():  # shared graph with a fixed schema: __Entity__ vertices
    from langchain.graph.pg_store_adapters.tigergraph_adapter import TigerGraphAdapter
    a = TigerGraphAdapter(env_cfg("TIGERGRAPH_GRAPH_DB_CONFIG"))
    conn = a.lc_graph.conn if hasattr(a.lc_graph, "conn") else a.conn

    def ids():
        return [v["v_id"] for v in conn.getVertices("__Entity__") or []]
    try:
        write_lc(a, "tigergraph")
        found = ids()
        # the schema has no "role": the victim check is that Alice is still there, once
        report("lc-tigergraph", ["manager"] * sum(i.replace("_", " ") == "FGSec Alice" for i in found),
               found.count("FGSecInjected"), len({i for i in found if i.replace("_", " ").startswith("FGSec c")}))
    finally:
        for i in ids():
            if i.startswith("FGSec"):
                conn.delVerticesById("__Entity__", i)
        for kind in ("__Document__", "Document", "__Chunk__"):
            for i in ("fgsec-1", "fgsec-2"):
                try:
                    conn.delVerticesById(kind, i)
                except Exception:
                    pass


# ── RDF stores: one named graph in the shared dataset ───────────────────────

def rdf(check, adapter, select, update):
    from rdf.kg_to_rdf_converter import KGToRDFConverter
    graph = f"http://fgsec/names/{check}"
    evil = " . <urn:FGSecInjected> <urn:p> 'v' . <urn:x>\n@prefix y"
    names = PAYLOADS + ["Dave\n@prefix q", evil, "Eve <urn:FGSecInjected> <urn:p> <urn:o> . {| x", "Dave\u2028Smith"]
    try:
        for syntax in ("rdf_1.2", "rdf_star"):
            for i, (first, second) in enumerate(zip(names, names[1:] + names[:1])):
                a = EntityNode(name=first, label=first, properties={first: "v"})
                b = EntityNode(name=second, label="PERSON")
                node = TextNode(text="t", metadata={"ref_doc_id": f"d{i}", KG_NODES_KEY: [a, b], KG_RELATIONS_KEY: [
                    Relation(label=first, source_id=a.id, target_id=b.id, properties={first: first})]})
                adapter.store_rdf_annotations(KGToRDFConverter().convert([node], annotation_syntax=syntax)[1],
                                              graph_uri=graph)
            labels = set(select(f"SELECT ?v WHERE {{ GRAPH <{graph}> {{ ?s <http://www.w3.org/2000/01/rdf-schema#label> ?v }} }}"))
            injected = select(f"SELECT ?v WHERE {{ GRAPH <{graph}> {{ <urn:FGSecInjected> ?p ?v }} }}")
            ok = RESULTS.get(check, True) and labels == set(names) and not injected
            RESULTS[check] = ok
            print(f"[{check:14}] {syntax:8} injected: {len(injected)}  names stored exactly: "
                  f"{len(labels & set(names))}/{len(names)}  -> {'PASS' if ok else 'FAIL'}", flush=True)
            update(f"DROP SILENT GRAPH <{graph}>")
    finally:
        update(f"DROP SILENT GRAPH <{graph}>")


def sparql(query_url, update_url, auth=None):
    import requests

    def select(q):
        r = requests.post(query_url, data={"query": q}, headers={"Accept": "application/sparql-results+json"},
                          auth=auth, timeout=30)
        r.raise_for_status()
        return [b["v"]["value"] for b in r.json()["results"]["bindings"]]

    def update(q):
        requests.post(update_url, data={"update": q}, auth=auth, timeout=30).raise_for_status()
    return select, update


def rdf_fuseki():
    from rdf.store.rdf_store_factory import RDFStoreFactory
    base, ds = ENV.get("FUSEKI_BASE_URL", "http://localhost:3030"), ENV.get("FUSEKI_DATASET", "flexible-graphrag")
    user, pwd = ENV.get("FUSEKI_USERNAME"), ENV.get("FUSEKI_PASSWORD")
    a = RDFStoreFactory.create("fuseki", {"base_url": base, "dataset": ds, "username": user, "password": pwd})
    rdf("rdf-fuseki", a, *sparql(f"{base}/{ds}/query", f"{base}/{ds}/update", (user, pwd) if user else None))


def rdf_graphdb():
    from rdf.store.rdf_store_factory import RDFStoreFactory
    base, repo = ENV.get("GRAPHDB_BASE_URL", "http://localhost:7200"), ENV.get("GRAPHDB_REPOSITORY", "flexible-graphrag")
    auth = (ENV.get("GRAPHDB_USERNAME"), ENV.get("GRAPHDB_PASSWORD"))
    a = RDFStoreFactory.create("graphdb", {"base_url": base, "repository": repo, "username": auth[0], "password": auth[1]})
    url = f"{base}/repositories/{repo}"
    rdf("rdf-graphdb", a, *sparql(url, url + "/statements", auth))


def rdf_oxigraph():
    from rdf.store.rdf_store_factory import RDFStoreFactory
    url = ENV.get("OXIGRAPH_URL", "http://localhost:7878")
    rdf("rdf-oxigraph", RDFStoreFactory.create("oxigraph", {"url": url}), *sparql(f"{url}/query", f"{url}/update"))


def rdf_neptune():
    from langchain.graph.rdf_store_adapters.neptune_rdf_adapter import NeptuneRDFAdapter
    url = ENV.get("OXIGRAPH_URL", "http://localhost:7878")
    select, update = sparql(f"{url}/query", f"{url}/update")
    a = object.__new__(NeptuneRDFAdapter)
    a.logger, a.s3_bucket, a._sparql_update = logging.getLogger("neptune"), None, update
    rdf("rdf-neptune", a, select, update)


CHECKS = {name.replace("_", "-", 1): f for name, f in list(globals().items())
          if name.startswith(("li_", "lc_", "rdf_")) and callable(f)}

if __name__ == "__main__":
    for name in sys.argv[1:] or list(CHECKS):
        try:
            CHECKS[name]()
        except Exception as e:
            RESULTS[name] = False
            print(f"[{name:14}] ERROR {type(e).__name__}: {str(e)[:300]}")
            traceback.print_exc(limit=3)
        RESULTS.setdefault(name, False)
    failed = [s for s, ok in RESULTS.items() if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed" + (f"; failed: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)
