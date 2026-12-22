"""LangChain HydraDB property graph adapter.

Uses the official neo4j driver over Bolt. Writes stay inside HydraDB's
OpenCypher subset: integer ids, directed typed relationships, MERGE then SET,
and explicit property projections.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from llamaindex.graph.adapters.hydradb_adapter import (
    HydraDBPropertyGraphStore,
    cypher_ident,
    hydra_rel_id,
    hydra_vertex_id,
)

logger = logging.getLogger(__name__)


class HydraDBGraph:
    """Minimal LangChain-style graph object: ``query``, ``schema``, ``refresh_schema``."""

    def __init__(self, store: HydraDBPropertyGraphStore):
        self._store = store
        self.schema = store.get_schema_str()
        self.structured_schema: Dict[str, Any] = store.get_schema()

    def query(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        return self._store.structured_query(query, param_map=params)

    def refresh_schema(self) -> None:
        self.structured_schema = self._store.get_schema(refresh=True)
        self.schema = self._store.get_schema_str(refresh=True)

    def close(self) -> None:
        self._store.close()


class HydraDBAdapter:
    """HydraDB property graph adapter for the LangChain backend.

    Configuration:
    {
        "url": "bolt://127.0.0.1:7687",
        "token": "",
        "username": "",
        "password": "",
        "database": "default",
        "cell_id": ""
    }
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self._store = HydraDBPropertyGraphStore(
            url=config.get("url", "bolt://127.0.0.1:7687"),
            token=config.get("token") or None,
            username=config.get("username") or None,
            password=config.get("password") or None,
            database=config.get("database", "default"),
            cell_id=config.get("cell_id") or None,
        )
        self.lc_graph = HydraDBGraph(self._store)
        logger.info("Connected to HydraDB at %s", config.get("url", "bolt://127.0.0.1:7687"))

    def create_qa_chain(self, llm: Any):
        try:
            from langchain_community.chains.graph_qa.cypher import GraphCypherQAChain
        except ImportError:
            from langchain.chains import GraphCypherQAChain  # type: ignore
        return GraphCypherQAChain.from_llm(
            llm=llm,
            graph=self.lc_graph,
            verbose=False,
            allow_dangerous_requests=True,
        )

    def get_graph(self):
        return self.lc_graph

    def close(self) -> None:
        graph = getattr(self, "lc_graph", None)
        if graph is not None:
            graph.close()

    def add_graph_documents(self, graph_documents, include_source: bool = False, **kwargs) -> None:
        for document in graph_documents:
            source = getattr(document, "source", None)
            source_meta = dict(getattr(source, "metadata", None) or {})
            ref_doc_id = source_meta.get("ref_doc_id") or source_meta.get("doc_id")
            for node in document.nodes:
                li_id = str(node.id)
                label = cypher_ident(getattr(node, "type", None), "Entity")
                props = dict(getattr(node, "properties", None) or {})
                name = str(props.get("name") or li_id)
                query = (
                    f"MERGE (n:{label} {{id: $id}}) "
                    "SET n:__Node__, n:__Entity__, n.li_id = $li_id, n.name = $name, n.label = $label"
                )
                params: Dict[str, Any] = {
                    "id": hydra_vertex_id(li_id),
                    "li_id": li_id,
                    "name": name,
                    "label": label,
                }
                if ref_doc_id:
                    query += ", n.ref_doc_id = $ref_doc_id, n.doc_id = $doc_id"
                    params["ref_doc_id"] = str(ref_doc_id)
                    params["doc_id"] = str(ref_doc_id)
                self._store.structured_query(query, param_map=params)
                self._store._labels.update({"__Node__", "__Entity__", label})

            for rel in document.relationships:
                rel_type = cypher_ident(str(rel.type).replace(" ", "_"), "RELATED_TO")
                src = str(rel.source.id)
                tgt = str(rel.target.id)
                query = (
                    f"MATCH (a {{id: $src}}), (b {{id: $tgt}}) "
                    f"MERGE (a)-[r:{rel_type} {{id: $rid}}]->(b) "
                    "SET r.label = $label"
                )
                params = {
                    "src": hydra_vertex_id(src),
                    "tgt": hydra_vertex_id(tgt),
                    "rid": hydra_rel_id(src, rel_type, tgt),
                    "label": rel_type,
                }
                if ref_doc_id:
                    query += ", r.doc_id = $doc_id, r.ref_doc_id = $ref_doc_id"
                    params["doc_id"] = str(ref_doc_id)
                    params["ref_doc_id"] = str(ref_doc_id)
                self._store.structured_query(query, param_map=params)
                self._store._rel_types.add(rel_type)

            if include_source and source is not None:
                chunk_id = str(ref_doc_id or "source")
                text = str(getattr(source, "page_content", "") or "")
                self._store.structured_query(
                    "MERGE (n:Chunk {id: $id}) "
                    "SET n:__Node__, n.li_id = $li_id, n.text = $text, n.label = $label, "
                    "n.ref_doc_id = $ref_doc_id",
                    param_map={
                        "id": hydra_vertex_id(chunk_id),
                        "li_id": chunk_id,
                        "text": text,
                        "label": "text_chunk",
                        "ref_doc_id": str(ref_doc_id or chunk_id),
                    },
                )
                self._store._labels.update({"__Node__", "Chunk"})
                for node in document.nodes:
                    entity_id = str(node.id)
                    self._store.structured_query(
                        "MATCH (c {id: $chunk}), (e {id: $entity}) "
                        "MERGE (c)-[r:MENTIONS {id: $rid}]->(e) SET r.label = $label",
                        param_map={
                            "chunk": hydra_vertex_id(chunk_id),
                            "entity": hydra_vertex_id(entity_id),
                            "rid": hydra_rel_id(chunk_id, "MENTIONS", entity_id),
                            "label": "MENTIONS",
                        },
                    )
                self._store._rel_types.add("MENTIONS")

        try:
            self.lc_graph.refresh_schema()
        except Exception as exc:
            logger.debug("HydraDB refresh_schema after add_graph_documents: %s", exc)

    def delete(self, ref_doc_id: str) -> None:
        try:
            self._store.delete(ref_doc_id)
            logger.info("HydraDB: deleted nodes for ref_doc_id=%s", ref_doc_id)
        except Exception as exc:
            logger.warning("HydraDB delete failed for ref_doc_id=%s: %s", ref_doc_id, exc)

    def normalize_entity_names(self) -> None:
        try:
            self._store.structured_query(
                "MATCH (n:__Entity__) WHERE n.name IS NULL AND n.li_id IS NOT NULL "
                "SET n.name = n.li_id"
            )
        except Exception as exc:
            logger.warning("HydraDB normalize_entity_names failed: %s", exc)


__all__ = ["HydraDBAdapter", "HydraDBGraph"]
