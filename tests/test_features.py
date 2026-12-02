"""Uji fitur Search, Explore, Query console, dan validasi SHACL."""

import time

import pytest
from fastapi.testclient import TestClient
from rdflib import Graph, Literal, URIRef

from app.main import app
from app.services.graph_store import D, PDP
from app.services.shacl import load_shapes, run_validation
from app.services.sparql_console import SparqlConsole, SparqlError, get_console
from app.services.store import get_knowledge_graph

API = "/api/v1"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


# --------------------------------------------------------------------- search
def test_search_ranks_breach_notification_first(client):
    data = client.get(f"{API}/search", params={"q": "kebocoran data"}).json()
    labels = [hit["label"] for hit in data["results"]]
    assert labels[0].startswith("Pasal 46")
    assert data["total"] < 40


def test_search_filters_build_sparql_and_restrict_results(client):
    data = client.get(
        f"{API}/search", params={"actor": "PengendaliDataPribadi", "norm_type": "Kewajiban", "limit": 100}
    ).json()
    assert "?norm a pdp:Kewajiban" in data["sparql"]
    assert "pdp:appliesTo d:PengendaliDataPribadi" in data["sparql"]
    assert data["total"] == len(data["results"]) > 0
    for hit in data["results"]:
        assert "Kewajiban" in hit["norm_types"]
        assert "Pengendali Data Pribadi" in hit["actors"]


def test_search_bab_filter_only_returns_pasal_in_that_bab(client):
    data = client.get(f"{API}/search", params={"bab": "Bab_I", "limit": 100}).json()
    assert data["total"] > 0
    assert {hit["number"] for hit in data["results"]} <= {1, 2}


def test_search_explicit_reference_is_first(client):
    data = client.get(f"{API}/search", params={"q": "Pasal 65 ayat (2)"}).json()
    assert data["results"][0]["id"] == "Pasal_65_ayat_2"


def test_search_empty_result(client):
    data = client.get(f"{API}/search", params={"q": "zzzqqq"}).json()
    assert data["total"] == 0 and data["results"] == []


@pytest.mark.parametrize("params", [{"actor": "x} . ?a ?b ?c"}, {"actor": "Tidak_Ada"}, {"bab": "Bab_C"}])
def test_search_rejects_unknown_or_unsafe_filters(client, params):
    assert client.get(f"{API}/search", params=params).status_code == 422


def test_search_facets(client):
    data = client.get(f"{API}/search/facets").json()
    assert {f["id"] for f in data["norm_types"]} == {"Kewajiban", "Hak", "Larangan", "Sanksi"}
    assert any(a["id"] == "PengendaliDataPribadi" for a in data["actors"])
    assert len(data["babs"]) == 16 and data["babs"][0]["id"] == "Bab_I"


# -------------------------------------------------------------------- explore
def test_explore_pasal_46_aggregates_its_ayat(client):
    data = client.get(f"{API}/provisions/Pasal_46").json()
    assert [c["kind"] for c in data["breadcrumb"]] == ["dokumen", "bab", "pasal"]
    assert [c["id"] for c in data["children"]] == ["Pasal_46_ayat_1", "Pasal_46_ayat_2", "Pasal_46_ayat_3"]
    assert {s["id"] for s in data["sanctions"]} >= {"Pasal_57_ayat_2", "Pasal_57_ayat_3"}
    assert [e["id"] for e in data["exceptions"]] == ["Pasal_50_ayat_1"]
    assert any(n["deadline"] == "3x24 jam" for n in data["norms"])
    assert data["prev_id"] == "Pasal_45" and data["next_id"] == "Pasal_47"
    node_ids = {n["id"] for n in data["graph"]["nodes"]}
    for edge in data["graph"]["edges"]:
        assert edge["source"] in node_ids and edge["target"] in node_ids


def test_explore_accepts_human_label(client):
    data = client.get(f"{API}/provisions/Pasal 65 ayat (2)").json()
    assert data["id"] == "Pasal_65_ayat_2"
    assert [b["kind"] for b in data["breadcrumb"]][-2:] == ["pasal", "ayat"]
    assert "Pasal_67_ayat_2" in {s["id"] for s in data["sanctions"]}


def test_explore_exception_for(client):
    data = client.get(f"{API}/provisions/Pasal_50_ayat_1").json()
    assert "Pasal_46_ayat_1" in {e["id"] for e in data["exception_for"]}


def test_explore_concepts_include_definitions(client):
    data = client.get(f"{API}/provisions/Pasal_1").json()
    assert any(c["defined_here"] for c in data["concepts"])


def test_explore_unknown_provision(client):
    assert client.get(f"{API}/provisions/Pasal_999").status_code == 404


def test_provision_index(client):
    data = client.get(f"{API}/provisions").json()
    assert len(data["babs"]) == 16
    assert sum(len(b["pasal"]) for b in data["babs"]) == 76


# -------------------------------------------------------------- query console
def test_examples_all_run_and_return_rows(client):
    examples = client.get(f"{API}/sparql/examples").json()
    assert len(examples) >= 4
    for example in examples:
        response = client.post(f"{API}/sparql", json={"query": example["query"]})
        assert response.status_code == 200, example["id"]
        assert response.json()["row_count"] > 0, example["id"]


def test_indirect_reference_query_follows_chain(client):
    query = next(e for e in client.get(f"{API}/sparql/examples").json() if e["id"].startswith("cq1"))
    rows = client.post(f"{API}/sparql", json={"query": query["query"]}).json()["rows"]
    targets = {row[0]["provision_id"] for row in rows}
    # Pasal 70 (1) -> Pasal 67 (1) -> Pasal 65 (1): dua lompatan.
    assert {"Pasal_67_ayat_1", "Pasal_65_ayat_1"} <= targets


def test_ask_and_construct(client):
    ask = client.post(f"{API}/sparql", json={"query": "ASK { d:Pasal_46 a pdp:Pasal }"}).json()
    assert ask["kind"] == "ask" and ask["boolean"] is True
    construct = client.post(
        f"{API}/sparql", json={"query": "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o } LIMIT 3"}
    ).json()
    assert construct["kind"] == "construct" and construct["columns"] == ["subject", "predicate", "object"]


def test_row_limit_truncates(client):
    data = client.post(f"{API}/sparql", json={"query": "SELECT * WHERE { ?s ?p ?o }"}).json()
    assert data["truncated"] is True and data["row_count"] == 1000


@pytest.mark.parametrize(
    "query, kind",
    [
        ("SELECT * WHERE { ?s ?p }", "syntax"),
        ("INSERT DATA { <urn:a> <urn:b> <urn:c> }", "syntax"),
        ("DELETE WHERE { ?s ?p ?o }", "syntax"),
        ("SELECT * FROM <http://example.com/g> WHERE { ?s ?p ?o }", "forbidden"),
        ("SELECT * WHERE { SERVICE <http://169.254.169.254/latest> { ?s ?p ?o } }", "forbidden"),
        ("SELECT * WHERE { SERVICE ?endpoint { ?s ?p ?o } }", "forbidden"),
    ],
)
def test_unsafe_or_invalid_queries_are_rejected(client, query, kind):
    response = client.post(f"{API}/sparql", json={"query": query})
    assert response.status_code == 400
    assert response.json()["detail"]["kind"] == kind


def test_wikidata_service_passes_validation():
    console = get_console()
    console.prepare(
        "PREFIX wdt: <http://www.wikidata.org/prop/direct/> "
        "SELECT * WHERE { SERVICE <https://query.wikidata.org/sparql> { ?s wdt:P31 ?o } } LIMIT 1"
    )


def test_timeout_is_enforced():
    kg = get_knowledge_graph()
    console = SparqlConsole(kg.graph, set(), timeout=0.05, max_rows=10, max_concurrent=1, allowed_services=[])
    slow = "SELECT (COUNT(*) AS ?n) WHERE { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i }"
    started = time.monotonic()
    with pytest.raises(SparqlError) as error:
        console.run(slow)
    assert error.value.kind == "timeout"
    assert time.monotonic() - started < 1.0
    # Evaluasi benar-benar berhenti: slot dilepas dan query berikutnya bisa jalan.
    for _ in range(50):
        if console.slots.acquire(blocking=False):
            console.slots.release()
            break
        time.sleep(0.02)
    assert console.run("ASK { ?s ?p ?o }").boolean is True


# ---------------------------------------------------------------------- SHACL
def test_graph_conforms_to_shapes(client):
    report = client.get(f"{API}/validate").json()
    assert report["conforms"] is True and report["shapes"] >= 5


def test_shapes_catch_broken_data():
    broken = Graph()
    for triple in get_knowledge_graph().graph:
        broken.add(triple)
    broken.add((D.Pasal_46_ayat_1, PDP.refersTo, D.Pasal_999))
    broken.remove((D.Norm_46_1, PDP.appliesTo, None))
    broken.add((URIRef(D.Pasal_67_ayat_2), PDP.establishesNorm, D.Norm_67_1))
    broken.add((D.Norm_57_2, PDP.sanksiTipe, Literal("Teguran")))
    report = run_validation(broken, load_shapes())
    assert report.conforms is False
    messages = " ".join(v.message for v in report.violations)
    assert "refersTo" in messages
    assert "aktor" in messages
    assert "tepat satu pasal" in messages
    assert "jenis" in messages
