from fastapi.testclient import TestClient

from app.main import app


def test_search_finds_pasal_and_ayat():
    with TestClient(app) as client:
        response = client.get("/api/v1/explore/search", params={"q": "Pasal 46"})
    assert response.status_code == 200
    payload = response.json()
    ids = [item["id"] for item in payload["results"]]
    assert ids[0] == "Pasal_46"
    assert "Pasal_46_ayat_1" in ids


def test_search_uses_concepts_graph():
    with TestClient(app) as client:
        response = client.get("/api/v1/explore/search", params={"q": "Data biometrik"})
    assert response.status_code == 200
    results = response.json()["results"]
    assert any(item["id"] == "Concept_DataBiometrik" for item in results)


def test_concept_detail_exposes_source_mentions():
    with TestClient(app) as client:
        response = client.get("/api/v1/explore/entities/Concept_DataBiometrik")
    assert response.status_code == 200
    payload = response.json()
    provisions = [mention["provision"]["id"] for mention in payload["mentions"]]
    predicates = [triple["predicate"] for triple in payload["triples"]]
    assert "Pasal_4_ayat_2" in provisions
    assert any(predicate.endswith("mentionsConcept") for predicate in predicates)
    assert any(predicate.endswith("inProvision") for predicate in predicates)


def test_entity_detail_returns_outgoing_links_and_triples():
    with TestClient(app) as client:
        response = client.get("/api/v1/explore/entities/Pasal_46")
    assert response.status_code == 200
    payload = response.json()
    assert payload["entity"]["label"] == "Pasal 46"
    assert any(link["entity"]["id"] == "Pasal_46_ayat_1" for link in payload["outgoing"])
    assert any(triple["predicate"].endswith("hasPart") for triple in payload["triples"])


def test_graph_returns_actual_triples_without_mentions():
    with TestClient(app) as client:
        response = client.get("/api/v1/explore/entities/Pasal_46/graph", params={"depth": 1})
    assert response.status_code == 200
    payload = response.json()
    assert payload["center"].endswith("/Pasal_46")
    assert payload["nodes"]
    assert payload["edges"]
    assert all(edge["predicate"].startswith("https://") for edge in payload["edges"])
    assert all(node["type"] != "Mention" for node in payload["nodes"])
    center = next(node for node in payload["nodes"] if node["id"] == payload["center"])
    assert center["category"] == "Kewajiban"


def test_graph_rejects_depth_outside_supported_range():
    with TestClient(app) as client:
        shallow = client.get(
            "/api/v1/explore/entities/Pasal_46/graph",
            params={"depth": 0},
        )
        deep = client.get(
            "/api/v1/explore/entities/Pasal_46/graph",
            params={"depth": 4},
        )
    assert shallow.status_code == 422
    assert deep.status_code == 422


def test_unknown_entity_returns_404():
    with TestClient(app) as client:
        response = client.get("/api/v1/explore/entities/Pasal_999")
    assert response.status_code == 404


def _graph(entity_id, depth=2):
    with TestClient(app) as client:
        response = client.get(f"/api/v1/explore/entities/{entity_id}/graph", params={"depth": depth})
    assert response.status_code == 200
    payload = response.json()
    payload["by_id"] = {node["id"].rsplit("/", 1)[-1]: node for node in payload["nodes"]}
    return payload


def test_graph_does_not_expand_through_hub_nodes():
    # Pasal 35 belongs to Bab VI; the chapter's other ~36 pasal are siblings, not relations.
    payload = _graph("Pasal_35")
    assert "Bab_VI" in payload["by_id"]
    assert "Pasal_30" not in payload["by_id"]
    # The official-source overlay adds genuine letter units and explicit references.
    # Keep a compact two-hop graph while still excluding unrelated chapter siblings.
    assert len(payload["nodes"]) < 20
    assert {"Pasal_35_huruf_a", "Pasal_35_huruf_b"} <= set(payload["by_id"])
    # Source units and edge truncation change the exact hidden count.
    # The contract is that a non-centred chapter remains collapsed and reports hidden links.
    assert payload["by_id"]["Bab_VI"]["hidden"] > 0


def test_hub_at_the_centre_is_expanded():
    payload = _graph("Bab_VI", depth=1)
    assert "Pasal_35" in payload["by_id"]
    centre = payload["by_id"]["Bab_VI"]
    assert centre["hidden"] == 0


def test_graph_reports_relations_cut_by_the_size_limit():
    # The controller is directly related to 42 entities; only 40 nodes fit, centre included.
    payload = _graph("PengendaliDataPribadi", depth=1)
    assert len(payload["nodes"]) <= 40
    assert payload["truncated"] == 42 - (len(payload["nodes"]) - 1)
    small = _graph("Pasal_12_ayat_1")
    assert small["truncated"] == 0


def test_hub_centre_shows_only_its_direct_members():
    shallow = _graph("PengendaliDataPribadi", depth=1)
    deep = _graph("PengendaliDataPribadi", depth=2)
    assert set(deep["by_id"]) == set(shallow["by_id"])
    assert deep["truncated"] == shallow["truncated"]
