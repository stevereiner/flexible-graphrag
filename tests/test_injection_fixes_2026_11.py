"""Regression tests for the November 2026 security reports.

- Path traversal: content-source document names (Nuxeo titles, CMIS / Alfresco
  names, Drive names in the passthrough extractor) wrote outside the temp folder
- nGQL injection: LlamaIndex NebulaPropertyGraphStore put LLM-extracted ids,
  labels and property keys into nGQL without escaping

Pure unit tests: no live backend, no databases.
"""
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "flexible-graphrag"))

from sources.base import safe_file_name, safe_temp_path  # noqa: E402

TRAVERSAL_NAMES = [
    "../OUTSIDE/pwned.txt",
    "..\\OUTSIDE\\pwned.txt",
    "/etc/cron.d/pwned",
    "C:\\Windows\\Temp\\pwned.txt",
    "a/b/../../../pwned.txt",
    "..",
    ".",
    "",
    "evil\x00.txt",
]


# ------------------------------------------------------------ path traversal

@pytest.mark.parametrize("name", TRAVERSAL_NAMES)
def test_safe_temp_path_stays_in_directory(tmp_path, name):
    p = Path(safe_temp_path(str(tmp_path), name))
    assert p.parent.resolve() == tmp_path.resolve()
    assert p.name not in ("", ".", "..")
    assert "\x00" not in p.name


def test_safe_file_name_keeps_ordinary_names():
    assert safe_file_name("space-station.txt") == "space-station.txt"
    assert safe_file_name("Quarterly report (final).docx") == "Quarterly report (final).docx"
    assert safe_file_name("../x.pdf") == "x.pdf"
    assert safe_file_name("..", fallback="note") == "note"


def test_safe_temp_path_refuses_symlink_escape(tmp_path):
    inside = tmp_path / "in"
    outside = tmp_path / "out"
    inside.mkdir()
    outside.mkdir()
    try:
        os.symlink(outside / "target.txt", inside / "link.txt")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    with pytest.raises(ValueError):
        safe_temp_path(str(inside), "link.txt")


def test_nuxeo_note_title_cannot_write_outside_temp_dir(tmp_path):
    from sources.nuxeo import NuxeoSource

    temp_dir = tmp_path / "downloads"
    temp_dir.mkdir()
    target = tmp_path / "OUTSIDE" / "pwned.txt"
    target.parent.mkdir()
    doc = {"id": "note-1", "name": "../OUTSIDE/pwned.txt", "kind": "note",
           "content_type": "text/plain", "note_text": "MARKER"}

    src = object.__new__(NuxeoSource)
    written = Path(src._download_document(doc, str(temp_dir)))

    assert not target.exists()
    assert written.parent.resolve() == temp_dir.resolve()
    assert written.read_text(encoding="utf-8") == "MARKER"


# ------------------------------------------------------------ nGQL injection

NGQL_PAYLOADS = [
    'X"); UPDATE VERTEX ON Node__ "target" SET label = "INJECTED"; #',
    'X\\',  # a trailing backslash escapes the closing quote
    'X"\n INSERT VERTEX Node__ (label) VALUES "INJECTED":("INJECTED"); #',
]
KEY_PAYLOAD = 'k`) VALUES "INJECTED":("INJECTED"); #'


def _recording_store():
    from llama_index.graph_stores.nebula.nebula_property_graph import NebulaPropertyGraphStore
    from llamaindex.graph.adapters.nebula_adapter import _install_ngql_injection_guard

    statements = []

    def structured_query(query, param_map=None, **kwargs):
        statements.append(query)
        return []

    store = object.__new__(NebulaPropertyGraphStore)
    store.structured_query = structured_query
    _install_ngql_injection_guard(store)
    return store, statements


def _outside_literals(stmt: str) -> str:
    """Statement text with "strings" and `identifiers` removed (what nGQL parses as syntax)."""
    stmt = re.sub(r'"[^"\\]*"', '""', stmt)
    return re.sub(r"`[^`\\]*`", "``", stmt)


def _assert_inert(statements):
    assert statements
    for stmt in statements:
        assert "\\" not in stmt, stmt
        rest = _outside_literals(stmt)
        assert "INJECTED" not in rest and "UPDATE" not in rest, stmt
        assert '"' not in rest.replace('""', ""), stmt
        assert rest.count(";") <= 1, stmt


@pytest.mark.parametrize("payload", NGQL_PAYLOADS)
def test_nebula_upsert_nodes_neutralizes_ids_labels_and_keys(payload):
    from llama_index.core.graph_stores.types import ChunkNode, EntityNode

    store, statements = _recording_store()
    chunk = ChunkNode(text="chunk text", id_="chunk-" + payload)
    entity = EntityNode(name=payload, label=payload,
                        properties={KEY_PAYLOAD: "v", "triplet_source_id": "chunk-" + payload})
    store.upsert_nodes([chunk, entity])
    _assert_inert(statements)


@pytest.mark.parametrize("payload", NGQL_PAYLOADS)
def test_nebula_upsert_relations_neutralizes_label_ids_and_keys(payload):
    from llama_index.core.graph_stores.types import Relation

    store, statements = _recording_store()
    store.upsert_relations([Relation(label=payload, source_id=payload, target_id="t" + payload,
                                     properties={KEY_PAYLOAD: 1})])
    _assert_inert(statements)


def test_nebula_ids_stay_consistent_between_nodes_and_relations():
    from llama_index.core.graph_stores.types import EntityNode, Relation

    store, statements = _recording_store()
    name = 'Acme "Corp" \\ Ltd'
    entity = EntityNode(name=name, label="ORG")
    store.upsert_nodes([entity])
    store.upsert_relations([Relation(label="REL", source_id=entity.id, target_id=entity.id)])
    vertex_ids = set(re.findall(r'"([^"]*)":\(', " ".join(statements)))
    edge_ids = set(re.findall(r'"([^"]*)"->"([^"]*)"', " ".join(statements))[0])
    assert edge_ids <= vertex_ids


def test_nebula_ordinary_values_unchanged():
    from llama_index.core.graph_stores.types import EntityNode

    store, statements = _recording_store()
    store.upsert_nodes([EntityNode(name="Space Station", label="PLACE",
                                   properties={"file_name": "a.txt"})])
    joined = " ".join(statements)
    assert '"Space Station"' in joined and '"PLACE"' in joined and "`file_name`" in joined


def test_nebula_delete_refuses_unsafe_stored_id():
    store, statements = _recording_store()
    store.structured_query('DELETE VERTEX "ok-id" WITH EDGE;')
    store.structured_query('DELETE VERTEX "x" WITH EDGE; DROP SPACE s; DELETE VERTEX "y" WITH EDGE;')
    assert statements == ['DELETE VERTEX "ok-id" WITH EDGE;']
