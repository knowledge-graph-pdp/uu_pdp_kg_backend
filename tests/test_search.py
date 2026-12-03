"""Uji fitur Search: ranking kata kunci, filter SPARQL, paginasi, dan kasus kosong."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

API = "/api/v1/search"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def search(client, **params):
    response = client.get(API, params=params)
    assert response.status_code == 200, response.text
    return response.json()


# ------------------------------------------------------------------ kata kunci
def test_breach_keyword_ranks_notification_first(client):
    data = search(client, q="kebocoran data")
    assert data["results"][0]["id"].startswith("Pasal_46")
    # Kata umum "data" tidak boleh menarik hampir semua pasal.
    assert data["total"] < 40


@pytest.mark.parametrize(
    "query, expected",
    [
        ("dpo", "Pasal_53"),
        ("persetujuan anak", "Pasal_25"),
        ("transfer data ke luar negeri", "Pasal_56"),
        ("menghapus data pribadi", "Pasal_8"),
    ],
)
def test_common_keywords_find_the_right_pasal(client, query, expected):
    numbers = {hit["id"].split("_ayat")[0] for hit in search(client, q=query)["results"][:5]}
    assert expected in numbers


def test_explicit_reference_is_ranked_first(client):
    assert search(client, q="Pasal 65 ayat (2)")["results"][0]["id"] == "Pasal_65_ayat_2"


def test_deadline_is_exposed_on_hits(client):
    hit = next(h for h in search(client, q="kebocoran")["results"] if h["id"] == "Pasal_46_ayat_1")
    assert hit["deadline"] == "3x24 jam"
    assert hit["norm_types"] == ["Kewajiban"]
    assert hit["actors"] == ["Pengendali Data Pribadi"]
    assert hit["bab"].startswith("Bab VI")


def test_norm_word_matches_criminal_sanctions(client):
    # Pasal pidana memakai kata "pidana"/"denda", bukan "sanksi"; tipe norma di graf yang menjembatani.
    assert search(client, q="sanksi korporasi")["results"][0]["id"].startswith("Pasal_70")
    ids = {hit["id"] for hit in search(client, q="sanksi", limit=100)["results"]}
    assert {"Pasal_57_ayat_2", "Pasal_67_ayat_1"} <= ids


@pytest.mark.parametrize("query", ["hak cipta lagu", "sanksi menurut GDPR", "UU ITE pencemaran nama baik"])
def test_out_of_scope_topics_return_empty(client, query):
    # Tanpa ini, kata "hak"/"sanksi" saja menarik belasan pasal yang tidak relevan.
    assert search(client, q=query)["total"] == 0


def test_unknown_keyword_returns_empty(client):
    data = search(client, q="zzzqqq")
    assert data["total"] == 0 and data["results"] == []


# --------------------------------------------------------------------- filter
def test_filters_are_translated_to_sparql(client):
    data = search(client, actor="PengendaliDataPribadi", norm_type="Kewajiban", limit=100)
    assert "?norm a pdp:Kewajiban" in data["sparql"]
    assert "?norm pdp:appliesTo d:PengendaliDataPribadi" in data["sparql"]
    assert data["total"] == len(data["results"]) > 0
    for hit in data["results"]:
        assert "Kewajiban" in hit["norm_types"]
        assert "Pengendali Data Pribadi" in hit["actors"]


@pytest.mark.parametrize("norm_type", ["Kewajiban", "Hak", "Larangan", "Sanksi"])
def test_each_norm_type_filter_returns_only_that_type(client, norm_type):
    data = search(client, norm_type=norm_type, limit=100)
    assert data["total"] > 0
    assert all(norm_type in hit["norm_types"] for hit in data["results"])


def test_bab_filter_only_returns_pasal_in_that_bab(client):
    data = search(client, bab="Bab_I", limit=100)
    assert data["total"] > 0
    assert {hit["number"] for hit in data["results"]} <= {1, 2}


def test_keyword_and_filters_combine(client):
    data = search(client, q="sanksi", norm_type="Sanksi", actor="Korporasi")
    assert data["total"] > 0
    assert all("Korporasi" in hit["actors"] for hit in data["results"])


def test_filters_with_no_match_return_empty(client):
    data = search(client, norm_type="Hak", actor="Korporasi")
    assert data["total"] == 0


def test_without_keyword_results_are_in_document_order(client):
    numbers = [hit["number"] for hit in search(client, limit=100)["results"]]
    assert numbers == sorted(numbers)


@pytest.mark.parametrize("params", [{"actor": "x} . ?a ?b ?c"}, {"actor": "Tidak_Ada"}, {"bab": "Bab_C"}])
def test_unknown_or_unsafe_filters_are_rejected(client, params):
    assert client.get(API, params=params).status_code == 422


def test_invalid_norm_type_is_rejected(client):
    assert client.get(API, params={"norm_type": "Pidana"}).status_code == 422


# ------------------------------------------------------------------- paginasi
def test_pagination_has_no_overlap_and_covers_total(client):
    first = search(client, limit=20, offset=0)
    second = search(client, limit=20, offset=20)
    assert first["total"] == second["total"]
    ids_first = {hit["id"] for hit in first["results"]}
    ids_second = {hit["id"] for hit in second["results"]}
    assert len(ids_first) == 20 and not ids_first & ids_second


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_pagination_bounds(client, params):
    assert client.get(API, params=params).status_code == 422


# --------------------------------------------------------------------- facets
def test_facets(client):
    data = client.get(f"{API}/facets").json()
    assert {f["id"] for f in data["norm_types"]} == {"Kewajiban", "Hak", "Larangan", "Sanksi"}
    assert data["actors"][0]["id"] == "PengendaliDataPribadi"
    assert len(data["babs"]) == 16 and data["babs"][0]["id"] == "Bab_I"
