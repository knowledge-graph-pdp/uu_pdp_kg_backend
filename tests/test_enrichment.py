"""Optional external context stays outside the legal answer graph."""
import pytest
from rdflib import URIRef

from app.core.config import Settings, settings
from app.services.explore_service import ExploreService
from app.services.graph_store import GraphStore
from app.services.query_worker import evaluate

SNAPSHOT = '''
@prefix d: <https://pdp-graph.example.org/data/> .
@prefix pdp: <https://pdp-graph.example.org/ontology#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix dc: <http://purl.org/dc/terms/> .
d:Concept_DataBiometrik skos:closeMatch <http://www.wikidata.org/entity/Q123> .
<http://www.wikidata.org/entity/Q123> rdfs:label "biometrics"@en ;
 dc:description "measurement of characteristics"@en ; skos:altLabel "biometry"@en .
d:Mapping_DataBiometrik a pdp:ExternalMapping ;
 rdf:subject d:Concept_DataBiometrik ; rdf:predicate skos:closeMatch ;
 rdf:object <http://www.wikidata.org/entity/Q123> ;
 pdp:mappingReason "Broader external context" ; dc:modified "2026-12-07T00:00:00Z" ;
 dc:source <https://www.wikidata.org/wiki/Special:EntityData/Q123.json> .
'''
QUERY = 'ASK { <https://pdp-graph.example.org/data/Concept_DataBiometrik> <http://www.w3.org/2004/02/skos/core#closeMatch> <http://www.wikidata.org/entity/Q123> }'


def test_snapshot_exposes_structured_external_reference_without_changing_ask(tmp_path):
    path = tmp_path / 'external.ttl'
    path.write_text(SNAPSHOT)
    service = ExploreService(settings.GRAPH_PATH, settings.CONCEPTS_PATH, path)
    detail = service.detail('Concept_DataBiometrik').model_dump()
    assert detail['external_references'] == [{
        'uri': 'http://www.wikidata.org/entity/Q123', 'label': 'biometrics',
        'description': 'measurement of characteristics', 'aliases': ['biometry'],
        'mapping_relation': 'http://www.w3.org/2004/02/skos/core#closeMatch',
        'mapping_reason': 'Broader external context', 'retrieved_at': '2026-12-07T00:00:00Z',
        'source_url': 'https://www.wikidata.org/wiki/Q123',
    }]
    assert evaluate(QUERY, settings.GRAPH_PATH, settings.CONCEPTS_PATH, path)['boolean'] is True
    assert evaluate(QUERY, settings.GRAPH_PATH, settings.CONCEPTS_PATH)['boolean'] is False
    assert not list(GraphStore(settings.GRAPH_PATH).graph.triples((None, None, URIRef('http://www.wikidata.org/entity/Q123'))))


@pytest.mark.parametrize('content', [None, '', 'invalid turtle', SNAPSHOT + '\n<urn:broken>'])
def test_optional_missing_empty_or_malformed_snapshot_leaves_local_graph_working(tmp_path, content):
    path = tmp_path / 'external.ttl'
    if content is not None:
        path.write_text(content)
    service = ExploreService(settings.GRAPH_PATH, settings.CONCEPTS_PATH, path)
    assert service.detail('Concept_DataBiometrik').external_references == []
    assert evaluate(QUERY, settings.GRAPH_PATH, settings.CONCEPTS_PATH, path)['boolean'] is False


def test_incomplete_mapping_is_not_exposed_as_a_reference(tmp_path):
    path = tmp_path / 'external.ttl'
    path.write_text(SNAPSHOT.replace('pdp:mappingReason "Broader external context" ;', ''))
    service = ExploreService(settings.GRAPH_PATH, settings.CONCEPTS_PATH, path)
    assert service.detail('Concept_DataBiometrik').external_references == []


def test_enrichment_path_can_be_disabled():
    assert Settings(ENRICHMENT_PATH=None).ENRICHMENT_PATH is None


def test_configured_snapshot_reaches_explore_and_query_endpoints(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services.explore_service import get_explore_service

    path = tmp_path / 'external.ttl'
    path.write_text(SNAPSHOT)
    monkeypatch.setattr(settings, 'ENRICHMENT_PATH', path)
    get_explore_service.cache_clear()
    try:
        with TestClient(app) as client:
            detail = client.get('/api/v1/explore/entities/Concept_DataBiometrik')
            assert detail.status_code == 200
            assert detail.json()['external_references'][0]['label'] == 'biometrics'
            result = client.post('/api/v1/query', json={'query': QUERY})
            assert result.status_code == 200
            assert result.json()['boolean'] is True
    finally:
        get_explore_service.cache_clear()


def test_committed_snapshot_links_to_wikidata_article_and_preserves_raw_provenance():
    from rdflib.namespace import DCTERMS

    service = ExploreService(settings.GRAPH_PATH, settings.CONCEPTS_PATH, settings.ENRICHMENT_PATH)
    reference = service.detail('Concept_DataPribadi').external_references[0]
    assert reference.uri == 'http://www.wikidata.org/entity/Q3702971'
    assert reference.source_url == 'https://www.wikidata.org/wiki/Q3702971'
    assert URIRef('https://www.wikidata.org/wiki/Special:EntityData/Q3702971.json') in set(service.enrichment.objects(None, DCTERMS.source))
