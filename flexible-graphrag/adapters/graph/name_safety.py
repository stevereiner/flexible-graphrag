"""One clean-up of the names a knowledge graph extraction returns, before any store sees them.

Entity types, relationship types, property names and entity names come from an LLM reading
document text, so they are untrusted. Graph query languages can't take a type or a property
name as a parameter, so sooner or later it is written into query text. Cleaning them once,
right after extraction, protects every store; each store's own quoting stays as a second layer.

- Types and property names are identifiers: word characters (any script), space, ``-`` and
  ``:`` stay (and ``.`` in a property name: Ladybug reads ``a.b`` as database.table), anything
  else becomes ``_``. Ordinary names, including ontology names such as
  ``WORKS_FOR``, ``Programming Language`` or ``company:Employee``, are unchanged.
- Entity names are content ("AT&T", "O'Brien", "Project {| Blue"): only control characters and
  line breaks become spaces. Quoting them is the store's job.
- Property values are never changed.

Framework neutral: works on LlamaIndex ``EntityNode`` / ``Relation`` and LangChain
``GraphDocument`` objects, and is idempotent.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, Iterable, List

logger = logging.getLogger(__name__)

__all__ = [
    "clean_name",
    "clean_type",
    "clean_key",
    "clean_properties",
    "clean_llama_nodes",
    "clean_graph_documents",
    "install_name_guard",
]

# C0 / C1 control characters and the Unicode line and paragraph separators
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]+")
_NOT_IDENTIFIER = re.compile(r"[^\w \-.:]+")
_DASHES = re.compile(r"-{2,}")  # "--" starts a comment in SQL


def clean_name(name: Any) -> str:
    """An entity name (or the id made from it) without control characters or line breaks.

    Each run becomes one space and nothing is trimmed, so a name and an id derived from it
    (LlamaIndex's EntityNode.id turns ``"`` into a space) still match after cleaning.
    """
    return _CONTROL.sub(" ", "" if name is None else str(name))


def _identifier(value: Any, fallback: str) -> str:
    text = _CONTROL.sub(" ", "" if value is None else str(value))
    text = _DASHES.sub("-", _NOT_IDENTIFIER.sub("_", text)).strip()
    return text if text.strip("_-.: ") else fallback


def clean_type(value: Any, fallback: str = "Entity") -> str:
    """An entity or relationship type that can't end a quoted identifier or start a comment."""
    return _identifier(str(value if value is not None else "").replace(".", "_"), fallback)


def clean_key(value: Any) -> str:
    """A property name, cleaned like a type."""
    return _identifier(value, "property")


def clean_properties(properties: Any) -> Dict[str, Any]:
    """*properties* with clean keys. A key that needed no cleaning wins over one that then
    has the same name, so a crafted key can't replace a real one such as ``ref_doc_id``."""
    properties = dict(properties or {})
    cleaned = {k: v for k, v in properties.items() if isinstance(k, str) and clean_key(k) == k}
    if len(cleaned) == len(properties):
        return properties
    result: Dict[str, Any] = {}
    for key, value in properties.items():
        if key in cleaned:
            result[key] = value
        elif clean_key(key) not in cleaned:
            result.setdefault(clean_key(key), value)
    return result


def _llama_updates(item: Any) -> Dict[str, Any]:
    """The fields of a LlamaIndex graph node or Relation that need cleaning, with clean values."""
    clean: Dict[str, Any] = {}
    is_relation = hasattr(item, "source_id")
    if getattr(item, "label", None):  # an empty label is filtered or defaulted elsewhere
        clean["label"] = clean_type(item.label, "RELATED_TO" if is_relation else "Entity")
    if is_relation:
        clean["source_id"] = clean_name(item.source_id)
        clean["target_id"] = clean_name(item.target_id)
    elif hasattr(item, "name"):
        clean["name"] = clean_name(item.name)
    if getattr(item, "properties", None):
        clean["properties"] = clean_properties(item.properties)
    return {k: v for k, v in clean.items() if v != getattr(item, k)}


def clean_llama_nodes(nodes: Iterable[Any]) -> None:
    """Clean the entities and relations LlamaIndex extractors left in the nodes' metadata, in place."""
    from llama_index.core.graph_stores.types import KG_NODES_KEY, KG_RELATIONS_KEY

    changed = 0
    for node in nodes or []:
        metadata = getattr(node, "metadata", None) or {}
        for key in (KG_NODES_KEY, KG_RELATIONS_KEY):
            for item in metadata.get(key) or []:
                updates = _llama_updates(item)
                for field, value in updates.items():
                    setattr(item, field, value)
                changed += bool(updates)
    if changed:
        logger.info("Cleaned unsafe characters from the names of %d extracted item(s)", changed)


def clean_graph_documents(graph_documents: Iterable[Any]) -> None:
    """Clean the nodes and relationships of LangChain ``GraphDocument`` objects, in place."""
    changed = 0

    def clean(item: Any, fallback: str) -> None:
        nonlocal changed
        clean_values = {"type": clean_type(item.type, fallback)}
        if hasattr(item, "id"):
            clean_values["id"] = clean_name(item.id)
        if getattr(item, "properties", None):
            clean_values["properties"] = clean_properties(item.properties)
        updates = {k: v for k, v in clean_values.items() if v != getattr(item, k)}
        for field, value in updates.items():
            setattr(item, field, value)
        changed += bool(updates)

    for doc in graph_documents or []:
        for node in getattr(doc, "nodes", None) or []:
            clean(node, "Entity")
        for rel in getattr(doc, "relationships", None) or []:
            clean(rel, "RELATED_TO")
            for endpoint in (rel.source, rel.target):
                if endpoint is not None:
                    clean(endpoint, "Entity")
    if changed:
        logger.info("Cleaned unsafe characters from the names of %d extracted item(s)", changed)


def install_name_guard(store: Any) -> None:
    """Make a LlamaIndex property graph store (this object only) clean every name it is given.

    Covers writes that don't come straight from an extraction (stored CocoIndex rows, Langflow
    components). Several upstream stores put types into `backticks` without removing backticks
    from them first. Items that need cleaning are copied, the caller's stay as they are.
    """
    if getattr(store, "_fg_name_guard", False):
        return

    def cleaned(items: Iterable[Any]) -> List[Any]:
        out = []
        for item in items or []:
            updates = _llama_updates(item)
            out.append(item.model_copy(update=updates) if updates else item)
        return out

    for method in ("upsert_nodes", "upsert_relations"):
        original = getattr(store, method, None)
        if original is None:
            continue

        def guarded(items, *args, _original=original, **kwargs):
            return _original(cleaned(items), *args, **kwargs)

        setattr(store, method, guarded)
    store._fg_name_guard = True
