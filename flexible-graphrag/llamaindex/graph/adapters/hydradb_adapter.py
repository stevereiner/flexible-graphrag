"""LlamaIndex HydraDB property graph adapter.

HydraDB speaks Bolt and accepts the official ``neo4j`` Python driver. Its
OpenCypher subset is narrower than Neo4j: directed typed relationships,
explicit property projections, MERGE on integer ids, and no APOC or
``db.schema.*`` procedures. This store stays inside that subset.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple
import hashlib
import json
import logging
import re

from llama_index.core.graph_stores.types import (
    ChunkNode,
    EntityNode,
    LabelledNode,
    PropertyGraphStore,
    Relation,
)
from llama_index.core.schema import BaseNode
from llama_index.core.vector_stores.types import VectorStoreQuery

from llamaindex.graph.pg_adapter import LlamaIndexPGAdapter

logger = logging.getLogger(__name__)

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_NON_IDENT = re.compile(r"[^A-Za-z0-9_]+")
_SKIP_PROPS = {"embedding", "text_embedding", "vector"}
_CORE_NODE_PROPS = (
    "li_id", "name", "label", "text", "ref_doc_id", "doc_id",
    "triplet_source_id", "props_json",
)
_CORE_REL_PROPS = (
    "label", "doc_id", "ref_doc_id", "triplet_source_id", "props_json",
)


def cypher_ident(name: Any, fallback: str = "Entity") -> str:
    """Return a HydraDB-safe unquoted identifier, or *fallback* if nothing remains."""
    raw = str(name if name is not None else "").strip()
    cleaned = _NON_IDENT.sub("_", raw).strip("_")
    if cleaned and cleaned[0].isdigit():
        cleaned = "_" + cleaned
    if cleaned and _IDENT.match(cleaned):
        return cleaned
    return fallback


def hydra_vertex_id(value: Any) -> int:
    """Map a LlamaIndex node id onto HydraDB's non-negative integer identity.

    HydraDB v0.6.0 only matches integer ids. Digit-only strings stay numeric;
    every other id is hashed into the signed 63-bit positive range.
    """
    if isinstance(value, bool):
        value = str(value)
    if isinstance(value, int) and value >= 0:
        return value
    text = str(value if value is not None else "")
    if text.isdigit():
        number = int(text)
        if 0 <= number <= 0x7FFFFFFFFFFFFFFF:
            return number
    digest = hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") & 0x7FFFFFFFFFFFFFFF


def hydra_rel_id(source_id: Any, rel_type: str, target_id: Any) -> int:
    return hydra_vertex_id(f"{source_id}|{rel_type}|{target_id}")


def _scalar(value: Any) -> Optional[Any]:
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, (int, float, str)):
        return value
    return None


def _safe_props(properties: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], Optional[str]]:
    """Split properties into HydraDB scalars and a JSON blob for the rest.

    Embeddings are dropped: this store sets ``supports_vector_queries = False``.
    """
    scalars: Dict[str, Any] = {}
    extra: Dict[str, Any] = {}
    for key, value in (properties or {}).items():
        if key in _SKIP_PROPS or "embedding" in str(key).lower():
            continue
        if key in ("id",):
            continue
        ident = cypher_ident(key, "")
        scalar = _scalar(value)
        if ident and scalar is not None:
            scalars[ident] = scalar
        elif value is not None:
            try:
                extra[str(key)] = value if isinstance(value, (dict, list, str, int, float, bool)) else str(value)
            except Exception:
                extra[str(key)] = str(value)
    blob = json.dumps(extra, default=str) if extra else None
    return scalars, blob


def _node_kind(node: LabelledNode) -> str:
    if isinstance(node, ChunkNode) or getattr(node, "label", "") in ("text_chunk", "Chunk"):
        return "chunk"
    return "entity"


def _node_labels(node: LabelledNode) -> List[str]:
    labels = ["__Node__"]
    if _node_kind(node) == "chunk":
        labels.append("Chunk")
    else:
        labels.append("__Entity__")
        entity_label = cypher_ident(getattr(node, "label", None), "")
        if entity_label and entity_label not in labels and entity_label not in ("entity", "Entity"):
            labels.append(entity_label)
        elif entity_label in ("entity",):
            labels.append("Entity")
    # unique, preserve order
    out: List[str] = []
    for lab in labels:
        if lab not in out:
            out.append(lab)
    return out


def _return_node(alias: str = "n") -> str:
    parts = [f"{alias}.{prop} AS {prop}" for prop in _CORE_NODE_PROPS]
    parts.append(f"{alias}.id AS hydra_id")
    return ", ".join(parts)


def _return_rel_ends() -> str:
    left = ", ".join(f"a.{p} AS a_{p}" for p in _CORE_NODE_PROPS)
    right = ", ".join(f"b.{p} AS b_{p}" for p in _CORE_NODE_PROPS)
    rel = ", ".join(f"r.{p} AS r_{p}" for p in _CORE_REL_PROPS)
    return f"{left}, {rel}, {right}, a.id AS a_hydra_id, b.id AS b_hydra_id"


class HydraDBPropertyGraphStore(PropertyGraphStore):
    """Property graph store backed by HydraDB over Bolt."""

    supports_structured_queries: bool = True
    supports_vector_queries: bool = False

    def __init__(
        self,
        url: str = "bolt://127.0.0.1:7687",
        token: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        database: str = "default",
        cell_id: Optional[str] = None,
        driver: Any = None,
    ):
        self.url = url or "bolt://127.0.0.1:7687"
        self.token = token or None
        self.username = username or None
        self.password = password or None
        self.database = database or "default"
        self.cell_id = cell_id or None
        self._labels: set[str] = set()
        self._rel_types: set[str] = set()
        self._owns_driver = driver is None
        if driver is not None:
            self._driver = driver
        else:
            from neo4j import GraphDatabase
            self._driver = GraphDatabase.driver(self.url, auth=self._auth())
        logger.info(
            "HydraDBPropertyGraphStore: url=%s database=%s cell_id=%s",
            self.url, self.database, self.cell_id,
        )

    def _auth(self):
        if self.token:
            from neo4j import bearer_auth
            return bearer_auth(self.token)
        if self.username or self.password:
            return (self.username or "", self.password or "")
        return None

    def _metadata(self) -> Optional[Dict[str, str]]:
        if self.cell_id:
            return {"hydradb.cell_id": str(self.cell_id)}
        return None

    def _run(self, query: str, param_map: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        params = dict(param_map or {})
        metadata = self._metadata()
        with self._driver.session(database=self.database) as session:
            if metadata:
                from neo4j import Query
                result = session.run(Query(query, metadata=metadata), params)
            else:
                result = session.run(query, params)
            rows = []
            for record in result:
                if hasattr(record, "data"):
                    rows.append(record.data())
                elif isinstance(record, dict):
                    rows.append(record)
                else:
                    rows.append(dict(record))
            return rows

    def structured_query(
        self, query: str, param_map: Optional[Dict[str, Any]] = None
    ) -> Any:
        return self._run(query, param_map)

    def _set_clause(self, alias: str, values: Dict[str, Any], prefix: str) -> Tuple[str, Dict[str, Any]]:
        assignments = []
        params: Dict[str, Any] = {}
        for key, value in values.items():
            ident = cypher_ident(key, "")
            if not ident or ident == "id":
                continue
            pname = f"{prefix}{ident}"
            assignments.append(f"{alias}.{ident} = ${pname}")
            params[pname] = value
        return ", ".join(assignments), params

    def upsert_nodes(self, nodes: Sequence[LabelledNode]) -> None:
        for node in nodes or []:
            li_id = str(getattr(node, "id", "") or "")
            if not li_id:
                continue
            labels = _node_labels(node)
            self._labels.update(labels)
            props = dict(getattr(node, "properties", None) or {})
            scalars, blob = _safe_props(props)
            values: Dict[str, Any] = {
                "li_id": li_id,
                "label": cypher_ident(getattr(node, "label", None), "Entity"),
            }
            name = getattr(node, "name", None) or props.get("name") or li_id
            values["name"] = str(name)
            if isinstance(node, ChunkNode) or _node_kind(node) == "chunk":
                text = getattr(node, "text", None) or props.get("text")
                if text is not None:
                    values["text"] = str(text)
            for key in ("ref_doc_id", "doc_id", "triplet_source_id"):
                if props.get(key) is not None:
                    values[key] = str(props[key])
            values.update({k: v for k, v in scalars.items() if k not in values})
            if blob:
                values["props_json"] = blob
            hid = hydra_vertex_id(li_id)
            primary = labels[-1] if labels else "Entity"
            set_sql, set_params = self._set_clause("n", values, "p_")
            label_sql = ", ".join(f"n:{lab}" for lab in labels)
            set_parts = [p for p in (label_sql, set_sql) if p]
            query = f"MERGE (n:{primary} {{id: $id}}) SET " + ", ".join(set_parts)
            params = {"id": hid, **set_params}
            self._run(query, params)

    def upsert_relations(self, relations: List[Relation]) -> None:
        mention_pairs = []
        seen_mentions = set()
        for rel in relations or []:
            rel_type = cypher_ident(getattr(rel, "label", None), "RELATED_TO")
            self._rel_types.add(rel_type)
            src = str(rel.source_id)
            tgt = str(rel.target_id)
            props = dict(getattr(rel, "properties", None) or {})
            scalars, blob = _safe_props(props)
            values: Dict[str, Any] = {"label": str(getattr(rel, "label", rel_type))}
            for key in ("doc_id", "ref_doc_id", "triplet_source_id"):
                if props.get(key) is not None:
                    values[key] = str(props[key])
            values.update({k: v for k, v in scalars.items() if k not in values})
            if blob:
                values["props_json"] = blob
            set_sql, set_params = self._set_clause("r", values, "p_")
            query = (
                f"MATCH (a {{id: $src}}), (b {{id: $tgt}}) "
                f"MERGE (a)-[r:{rel_type} {{id: $rid}}]->(b)"
            )
            if set_sql:
                query += " SET " + set_sql
            params = {
                "src": hydra_vertex_id(src),
                "tgt": hydra_vertex_id(tgt),
                "rid": hydra_rel_id(src, rel_type, tgt),
                **set_params,
            }
            self._run(query, params)
            chunk = props.get("triplet_source_id")
            if chunk:
                for end in (src, tgt):
                    key = (str(chunk), end)
                    if key not in seen_mentions:
                        seen_mentions.add(key)
                        mention_pairs.append(key)
        if mention_pairs:
            self._write_mentions(mention_pairs)

    def _write_mentions(self, pairs: List[Tuple[str, str]]) -> None:
        self._rel_types.add("MENTIONS")
        for chunk, entity in pairs:
            query = (
                "MATCH (c {id: $chunk}), (e {id: $entity}) "
                "MERGE (c)-[r:MENTIONS {id: $rid}]->(e) "
                "SET r.label = $label"
            )
            self._run(query, {
                "chunk": hydra_vertex_id(chunk),
                "entity": hydra_vertex_id(entity),
                "rid": hydra_rel_id(chunk, "MENTIONS", entity),
                "label": "MENTIONS",
            })

    def _row_to_node(self, row: Dict[str, Any], prefix: str = "") -> LabelledNode:
        def g(key: str) -> Any:
            return row.get(f"{prefix}{key}" if prefix else key)

        li_id = g("li_id") or str(g("hydra_id") or "")
        props: Dict[str, Any] = {"id": li_id}
        blob = g("props_json")
        if blob:
            try:
                extra = json.loads(blob)
                if isinstance(extra, dict):
                    props.update(extra)
            except (TypeError, ValueError):
                pass
        for key in _CORE_NODE_PROPS:
            value = g(key)
            if value is not None and key not in ("props_json",):
                props[key] = value
        label = str(g("label") or "entity")
        text = g("text")
        if label in ("text_chunk", "Chunk") or (text is not None and not g("name")):
            return ChunkNode(id_=str(li_id), text=str(text or ""), label="text_chunk", properties=props)
        name = str(g("name") or li_id)
        return EntityNode(name=name, label=label if label not in ("__Entity__", "__Node__") else "entity",
                          properties=props)

    def get(
        self,
        properties: Optional[dict] = None,
        ids: Optional[List[str]] = None,
    ) -> List[LabelledNode]:
        clauses = []
        params: Dict[str, Any] = {}
        if ids:
            clauses.append("n.li_id IN $ids")
            params["ids"] = [str(i) for i in ids]
        for i, (key, value) in enumerate((properties or {}).items()):
            ident = cypher_ident(key, "")
            if not ident:
                continue
            pname = f"prop_{i}"
            clauses.append(f"n.{ident} = ${pname}")
            params[pname] = value if _scalar(value) is not None else str(value)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        query = f"MATCH (n:__Node__){where} RETURN {_return_node('n')}"
        return [self._row_to_node(row) for row in self._run(query, params)]

    def _rel_types_for_query(self, relation_names: Optional[List[str]] = None) -> List[str]:
        if relation_names:
            return [cypher_ident(name, "RELATED_TO") for name in relation_names]
        types = sorted(self._rel_types)
        return types or ["RELATED_TO", "MENTIONS"]

    def get_triplets(
        self,
        entity_names: Optional[List[str]] = None,
        relation_names: Optional[List[str]] = None,
        properties: Optional[dict] = None,
        ids: Optional[List[str]] = None,
    ) -> List[Tuple[LabelledNode, Relation, LabelledNode]]:
        triplets = []
        for rel_type in self._rel_types_for_query(relation_names):
            clauses = []
            params: Dict[str, Any] = {}
            if entity_names:
                clauses.append("(a.name IN $entity_names OR b.name IN $entity_names)")
                params["entity_names"] = list(entity_names)
            if ids:
                clauses.append("(a.li_id IN $ids OR b.li_id IN $ids)")
                params["ids"] = [str(i) for i in ids]
            for i, (key, value) in enumerate((properties or {}).items()):
                ident = cypher_ident(key, "")
                if not ident:
                    continue
                pname = f"prop_{i}"
                clauses.append(f"r.{ident} = ${pname}")
                params[pname] = value if _scalar(value) is not None else str(value)
            where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
            query = (
                f"MATCH (a:__Node__)-[r:{rel_type}]->(b:__Node__){where} "
                f"RETURN {_return_rel_ends()}"
            )
            for row in self._run(query, params):
                triplets.append(self._row_to_triplet(row, rel_type))
        return triplets

    def _row_to_triplet(self, row: Dict[str, Any], rel_type: str) -> Tuple[LabelledNode, Relation, LabelledNode]:
        source = self._row_to_node(row, "a_")
        target = self._row_to_node(row, "b_")
        props: Dict[str, Any] = {}
        blob = row.get("r_props_json")
        if blob:
            try:
                extra = json.loads(blob)
                if isinstance(extra, dict):
                    props.update(extra)
            except (TypeError, ValueError):
                pass
        for key in _CORE_REL_PROPS:
            value = row.get(f"r_{key}")
            if value is not None and key != "props_json":
                props[key] = value
        label = str(row.get("r_label") or rel_type)
        return source, Relation(label=label, source_id=str(source.id), target_id=str(target.id), properties=props), target

    def get_rel_map(
        self,
        graph_nodes: List[LabelledNode],
        depth: int = 2,
        limit: int = 30,
        ignore_rels: Optional[List[str]] = None,
    ) -> List[Tuple[LabelledNode, Relation, LabelledNode]]:
        ignore = {cypher_ident(r, "") for r in (ignore_rels or [])}
        depth = max(1, int(depth or 1))
        limit = max(1, int(limit or 30))
        seen = set()
        out: List[Tuple[LabelledNode, Relation, LabelledNode]] = []
        frontier_ids = [str(getattr(n, "id", "") or "") for n in graph_nodes or [] if getattr(n, "id", None)]
        rel_types = [t for t in self._rel_types_for_query() if t not in ignore]
        for _hop in range(depth):
            if not frontier_ids or len(out) >= limit:
                break
            next_ids: List[str] = []
            hid_list = [hydra_vertex_id(i) for i in frontier_ids]
            for rel_type in rel_types:
                for where, neighbor_from_target in (
                    ("a.id IN $ids", True),
                    ("b.id IN $ids", False),
                ):
                    query = (
                        f"MATCH (a:__Node__)-[r:{rel_type}]->(b:__Node__) WHERE {where} "
                        f"RETURN {_return_rel_ends()} LIMIT $limit"
                    )
                    rows = self._run(query, {"ids": hid_list, "limit": limit})
                    for row in rows:
                        trip = self._row_to_triplet(row, rel_type)
                        key = (trip[0].id, trip[1].label, trip[2].id)
                        if key in seen:
                            continue
                        seen.add(key)
                        out.append(trip)
                        next_ids.append(str(trip[2].id if neighbor_from_target else trip[0].id))
                        if len(out) >= limit:
                            return out
            frontier_ids = next_ids
        return out

    def delete(
        self,
        entity_names: Optional[List[str]] = None,
        relation_names: Optional[List[str]] = None,
        properties: Optional[dict] = None,
        ids: Optional[List[str]] = None,
    ) -> None:
        # LlamaIndexPGAdapter.delete(ref_doc_id) passes a single string here.
        if isinstance(entity_names, str) and relation_names is None and properties is None and ids is None:
            self._delete_ref_doc(entity_names)
            return
        if isinstance(ids, str):
            ids = [ids]
        rel_types = self._rel_types_for_query(relation_names)
        if relation_names or (properties and not entity_names and not ids):
            for rel_type in rel_types:
                clauses = []
                params: Dict[str, Any] = {}
                for i, (key, value) in enumerate((properties or {}).items()):
                    ident = cypher_ident(key, "")
                    if not ident:
                        continue
                    pname = f"prop_{i}"
                    clauses.append(f"r.{ident} = ${pname}")
                    params[pname] = value if _scalar(value) is not None else str(value)
                where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
                self._run(
                    f"MATCH (a:__Node__)-[r:{rel_type}]->(b:__Node__){where} DELETE r",
                    params,
                )
        node_clauses = []
        node_params: Dict[str, Any] = {}
        if ids:
            node_clauses.append("n.li_id IN $ids")
            node_params["ids"] = [str(i) for i in ids]
        if entity_names:
            node_clauses.append("n.name IN $entity_names")
            node_params["entity_names"] = list(entity_names)
        for i, (key, value) in enumerate((properties or {}).items()):
            if relation_names:
                break
            ident = cypher_ident(key, "")
            if not ident:
                continue
            pname = f"nprop_{i}"
            node_clauses.append(f"n.{ident} = ${pname}")
            node_params[pname] = value if _scalar(value) is not None else str(value)
        if node_clauses:
            where = " WHERE " + " AND ".join(node_clauses)
            self._run(f"MATCH (n:__Node__){where} DETACH DELETE n", node_params)

    def _delete_ref_doc(self, ref_doc_id: str) -> None:
        params = {"rid": str(ref_doc_id)}
        for rel_type in self._rel_types_for_query():
            self._run(
                f"MATCH (a:__Node__)-[r:{rel_type}]->(b:__Node__) "
                "WHERE r.doc_id = $rid OR r.ref_doc_id = $rid DELETE r",
                params,
            )
        self._run(
            "MATCH (n:Chunk) WHERE n.ref_doc_id = $rid DETACH DELETE n",
            params,
        )
        self._run(
            "MATCH (n:__Entity__) WHERE n.ref_doc_id = $rid OR n.doc_id = $rid DETACH DELETE n",
            params,
        )

    def get_schema(self, refresh: bool = False) -> Any:
        return {
            "store": "hydradb",
            "database": self.database,
            "labels": sorted(self._labels),
            "relationship_types": sorted(self._rel_types),
            "note": (
                "HydraDB has no CALL db.schema procedures. This summary lists "
                "labels and relationship types written through this store."
            ),
        }

    def get_schema_str(self, refresh: bool = False) -> str:
        schema = self.get_schema(refresh=refresh)
        labels = ", ".join(schema["labels"]) or "(none recorded)"
        rels = ", ".join(schema["relationship_types"]) or "(none recorded)"
        return (
            f"HydraDB database '{schema['database']}'. "
            f"Node labels: {labels}. Relationship types: {rels}."
        )

    def vector_query(
        self, query: VectorStoreQuery, **kwargs: Any
    ) -> Tuple[List[LabelledNode], List[float]]:
        return [], []

    def get_llama_nodes(self, node_ids: List[str]) -> List[BaseNode]:
        return []

    def close(self) -> None:
        driver = getattr(self, "_driver", None)
        if driver is None:
            return
        try:
            driver.close()
        except Exception as exc:
            logger.debug("HydraDB driver close failed: %s", exc)
        self._driver = None


class LlamaIndexHydraDBAdapter(LlamaIndexPGAdapter):
    """LlamaIndex property graph adapter backed by HydraDB.

    Configuration keys
    ------------------
    url        Bolt URL (default ``bolt://127.0.0.1:7687``)
    token      Optional bearer token
    username   Optional basic-auth username
    password   Optional basic-auth password
    database   Database name (default ``default``)
    cell_id    Optional HydraDB cell routing id
    """

    def __init__(self, config: Dict[str, Any], embed_dim: Optional[int] = None):
        url = config.get("url", "bolt://127.0.0.1:7687")
        store = HydraDBPropertyGraphStore(
            url=url,
            token=config.get("token") or None,
            username=config.get("username") or None,
            password=config.get("password") or None,
            database=config.get("database", "default"),
            cell_id=config.get("cell_id") or None,
        )
        super().__init__(store)
        logger.info("LlamaIndexHydraDBAdapter: url=%s database=%s", url, store.database)


__all__ = [
    "HydraDBPropertyGraphStore",
    "LlamaIndexHydraDBAdapter",
    "cypher_ident",
    "hydra_vertex_id",
]
