"""LlamaIndex ArcadeDB property graph adapter."""
from __future__ import annotations
from typing import Dict, Any, Optional
import logging
import re

from llamaindex.graph.pg_adapter import LlamaIndexPGAdapter, key_entities_by_id

logger = logging.getLogger(__name__)

_PLAIN_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _sql_identifier(name: Any) -> str:
    """A property name for ArcadeDB SQL: as it is if plain, else in backticks it can't end."""
    name = str(name)
    if _PLAIN_IDENTIFIER.fullmatch(name):
        return name
    return "`" + (re.sub(r"[`\\\x00-\x1f]", "", name) or "property") + "`"


def _bare_type(value: Any, fallback: str) -> str:
    """A type name that is safe without quotes: letters, digits and ``_``."""
    cleaned = re.sub(r"\W+", "_", str(value or "").strip())
    if not cleaned.strip("_"):
        return fallback
    return "_" + cleaned if cleaned[0].isdigit() else cleaned


def _install_sql_injection_guard(store) -> None:
    """Make names from documents safe in the SQL that ArcadeDBPropertyGraphStore builds.

    The store (0.4.4) writes relationship types unquoted into CREATE EDGE, and quotes a
    property name only if it contains a space, without removing backticks. Entity types are
    checked by the store itself, except those of nodes that are neither entity nor chunk.
    """
    from llama_index.core.graph_stores.types import ChunkNode, EntityNode

    original_nodes = store.upsert_nodes
    original_relations = store.upsert_relations

    def upsert_nodes(nodes):
        safe = []
        for node in nodes:
            if not isinstance(node, (EntityNode, ChunkNode)):  # these property names go in unquoted
                node = node.model_copy(update={
                    "label": _bare_type(node.label, "Entity"),
                    "properties": {_bare_type(k, "property"): v for k, v in (node.properties or {}).items()},
                })
            safe.append(node)
        return original_nodes(safe)

    def upsert_relations(relations):
        # an empty type stays empty: the store skips that relation
        return original_relations([
            r.model_copy(update={"label": _bare_type(r.label, "RELATED_TO")})
            if r.label and str(r.label).strip() else r
            for r in relations
        ])

    store._sql_identifier = _sql_identifier
    store.upsert_nodes = upsert_nodes
    store.upsert_relations = upsert_relations


class LlamaIndexArcadeDBAdapter(LlamaIndexPGAdapter):
    """LlamaIndex property graph adapter backed by ArcadeDB.

    Configuration keys
    ------------------
    host / port           Remote connection (defaults ``localhost:2480``)
    username / password   Auth credentials
    database              Database name (default ``flexible_graphrag``)
    include_basic_schema  Include basic node/edge schema (default ``True``)
    mode                  ``remote`` (default) or ``embedded``
    db_path               Path for embedded mode (default ``./arcadedb_data``)
    embedded_server       Start embedded HTTP server (default ``False``)
    embedded_server_port  Port for embedded HTTP server (default ``2482``)
    """

    def __init__(self, config: Dict[str, Any], embed_dim: Optional[int] = None):
        from llama_index.graph_stores.arcadedb import ArcadeDBPropertyGraphStore

        database = config.get("database", "flexible_graphrag")
        include_basic_schema = config.get("include_basic_schema", True)
        mode = config.get("mode", "remote")

        if mode == "embedded":
            db_path = config.get("db_path", "./arcadedb_data")
            embedded_server = config.get("embedded_server", False)
            embedded_server_port = config.get("embedded_server_port", 2482)
            store = ArcadeDBPropertyGraphStore(
                mode="embedded",
                db_path=db_path,
                database=database,
                embedded_server=embedded_server,
                embedded_server_port=embedded_server_port,
                embedded_server_password=config.get("embedded_server_password"),
                embedding_dimension=embed_dim,
                include_basic_schema=include_basic_schema,
            )
            logger.info("LlamaIndexArcadeDBAdapter: embedded db_path=%s embed_dim=%s", db_path, embed_dim)
        else:
            host = config.get("host", "localhost")
            port = config.get("port", 2480)
            store = ArcadeDBPropertyGraphStore(
                host=host,
                port=port,
                username=config.get("username", "root"),
                password=config.get("password", "playwithdata"),
                database=database,
                embedding_dimension=embed_dim,
                include_basic_schema=include_basic_schema,
            )
            logger.info("LlamaIndexArcadeDBAdapter: host=%s:%s embed_dim=%s", host, port, embed_dim)
        _install_sql_injection_guard(store)
        key_entities_by_id(store)
        super().__init__(store)


__all__ = ["LlamaIndexArcadeDBAdapter"]
