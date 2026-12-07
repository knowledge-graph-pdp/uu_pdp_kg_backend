"""Offline checks for curated, provenance-preserving enrichment."""
import importlib.util
import json
from pathlib import Path
import pytest
from rdflib import Graph, Namespace, RDF, RDFS, Literal
from rdflib.namespace import SKOS, DCTERMS

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('enrichment_pipeline', ROOT / 'scripts/enrich_wikidata.py')
pipeline = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pipeline)
D = Namespace('https://pdp-graph.example.org/data/')
PDP = Namespace('https://pdp-graph.example.org/ontology#')


def test_offline_fixture_preserves_languages_and_mapping_metadata():
    entity = {'id': 'Q123', 'lastrevid': 42, 'modified': '2026-01-01T00:00:00Z',
              'labels': {'en': {'value': 'example'}, 'id': {'value': 'contoh'}, 'fr': {'value': 'exemple'}},
              'descriptions': {'en': {'value': 'description'}},
              'aliases': {'id': [{'value': 'alias'}]}}
    row = {'concept': 'DataPribadi', 'entity_id': 'Q123', 'relation': 'closeMatch', 'mapping_reason': 'Curated scope comparison'}
    g = pipeline.build_graph([row], {'Q123': entity}, '2026-01-02T00:00:00Z')
    external = Namespace('http://www.wikidata.org/entity/').Q123
    assert (D.Concept_DataPribadi, SKOS.closeMatch, external) in g
    assert (external, RDFS.label, Literal('contoh', lang='id')) in g
    assert (external, SKOS.altLabel, Literal('alias', lang='id')) in g
    assert not list(g.triples((external, RDFS.label, Literal('exemple', lang='fr'))))
    record = D.Mapping_DataPribadi
    assert (record, RDF.subject, D.Concept_DataPribadi) in g
    assert str(g.value(record, PDP.sourceRevision)) == '42'
    assert str(g.value(record, DCTERMS.modified)) == '2026-01-02T00:00:00+00:00'
    assert not list(g.triples((None, PDP.verified, None)))


def test_exact_match_is_rejected():
    with pytest.raises(ValueError, match='relation'):
        pipeline.build_graph([{'concept': 'DataPribadi', 'entity_id': 'Q123', 'relation': 'exactMatch', 'mapping_reason': 'unsafe'}], {}, '2026-01-01T00:00:00Z')


def test_committed_snapshots_reproduce_rdf():
    manifest = json.loads((ROOT / 'data/wikidata/manifest.json').read_text())
    entities = pipeline.load_snapshots(ROOT / 'data/wikidata/raw', manifest['mappings'])
    expected = pipeline.build_graph(manifest['mappings'], entities, manifest['retrieved_at'])
    actual = Graph().parse(ROOT / 'data/pdp_enrichment.ttl')
    assert set(expected) == set(actual)
    local = Graph().parse(ROOT / 'data/pdp_concepts.ttl')
    assert 5 <= len(manifest['mappings']) <= 8
    for row in manifest['mappings']:
        assert (D['Concept_' + row['concept']], RDF.type, SKOS.Concept) in local
        assert entities[row['entity_id']]['lastrevid'] > 0


def test_security_mentions_exclude_national_security_exceptions():
    local = Graph().parse(ROOT / 'data/pdp_concepts.ttl')
    provisions = {local.value(m, PDP.inProvision) for m in local.subjects(PDP.mentionsConcept, D.Concept_Keamanan)}
    assert D.Pasal_15_ayat_1 not in provisions
    assert D.Pasal_50_ayat_1 not in provisions
    assert D.Pasal_35 in provisions
    assert D.Pasal_39_ayat_2 in provisions
    assert local.value(D.Concept_Keamanan, PDP.verified).toPython() is False


@pytest.mark.parametrize("failure", ["network", "validation"])
def test_fetch_failure_leaves_existing_snapshot_and_manifest_untouched(tmp_path, monkeypatch, failure):
    import subprocess
    root = tmp_path
    directory = root / 'data/wikidata/raw'
    directory.mkdir(parents=True)
    mappings = [{'entity_id': 'Q1'}, {'entity_id': 'Q2'}]
    manifest_path = directory.parent / 'manifest.json'
    original = json.dumps({'retrieved_at': 'old', 'mappings': mappings})
    manifest_path.write_text(original)
    (directory / 'Q1.json').write_text('original')
    calls = []
    def fake_run(*args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            if failure == 'network':
                raise subprocess.CalledProcessError(22, 'curl')
            return subprocess.CompletedProcess('curl', 0, b'{"entities": {"Q2": {"id": "Q2"}}}')
        return subprocess.CompletedProcess('curl', 0, json.dumps({'entities': {'Q1': {'id': 'Q1', 'lastrevid': 1, 'modified': '2026-01-01T00:00:00Z'}}}).encode())
    monkeypatch.setattr(pipeline.subprocess, 'run', fake_run)
    monkeypatch.setattr(pipeline, 'ROOT', root)
    monkeypatch.setattr('sys.argv', ['enrich_wikidata.py', '--fetch'])
    with pytest.raises((subprocess.CalledProcessError, ValueError)):
        pipeline.main()
    assert (directory / 'Q1.json').read_text() == 'original'
    assert manifest_path.read_text() == original


def test_invalid_qid_is_rejected_before_path_access(tmp_path):
    with pytest.raises(ValueError, match='entity ID'):
        pipeline.load_snapshots(tmp_path, [{'entity_id': '../Q1'}])
