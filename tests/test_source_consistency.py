from pathlib import Path

from rdflib import Graph, Literal, RDF

from app.services.graph_store import D, PDP, GraphStore

DATA = Path(__file__).resolve().parents[1] / 'data'


def test_portability_right_has_separate_ayat_and_exception_links():
    store = GraphStore(DATA / 'pdp_graph.ttl')
    assert store.provisions['Pasal_13'].parts == [f'Pasal_13_ayat_{n}' for n in (1, 2, 3)]
    assert 'mengirim' not in store.provisions['Pasal_13_ayat_1'].summary
    assert 'aman' in store.provisions['Pasal_13_ayat_2'].summary
    assert 'Peraturan Pemerintah' in store.provisions['Pasal_13_ayat_3'].summary
    assert store.provisions['Pasal_13_ayat_2'] in store.related(store.provisions['Pasal_15_ayat_1'])


def test_graph_validation_reports_dangling_reference(tmp_path):
    path = tmp_path / 'broken.ttl'
    path.write_text('''@prefix pdp: <https://pdp-graph.example.org/ontology#> .
@prefix d: <https://pdp-graph.example.org/data/> .
d:Pasal_1 a pdp:Pasal ; pdp:refersTo d:Pasal_99 .''')
    store = GraphStore(path)
    assert any('Pasal_99' in issue for issue in store.validate_consistency())
