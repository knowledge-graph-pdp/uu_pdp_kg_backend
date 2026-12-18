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


def test_source_text_is_distinct_from_summary_and_never_auto_verified(tmp_path):
    from app.services.context import build_context
    path = tmp_path / 'source.ttl'
    path.write_text('''@prefix pdp: <https://pdp-graph.example.org/ontology#> .
@prefix d: <https://pdp-graph.example.org/data/> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
d:Pasal_1 a pdp:Pasal ; pdp:ringkasan "A summary" ;
 pdp:fullText "Original legal text" ; prov:wasDerivedFrom d:source ; pdp:sourcePage 2 .
d:source dcterms:source <https://official.example/law.pdf> ; pdp:sha256 "abc" .''')
    store = GraphStore(path)
    provision = store.provisions['Pasal_1']
    assert provision.source_text == 'Original legal text'
    assert provision.summary == 'A summary'
    assert provision.source_url == 'https://official.example/law.pdf'
    assert provision.source_document_sha256 == 'abc'
    assert provision.verified is False
    context, _ = build_context(store, ['Pasal_1'], 1)
    assert 'teks sumber: Original legal text' in context
    assert 'ringkasan: A summary' in context


def test_answer_evidence_is_explicitly_graph_only_for_legacy_graph():
    from app.services.answer_builder import build_answer
    store = GraphStore(DATA / 'pdp_graph.ttl', load_sources=False)
    response = build_answer(store, 'Apa hak portabilitas?', store.provisions['Pasal_13_ayat_2'], [])
    assert response.cited_ids == ['Pasal_13_ayat_2', 'Pasal_15_ayat_1']
    assert response.source_evidence[0].verified is False
    assert response.source_evidence[0].source_text is None
    assert response.verification_status == 'graph_only'


def test_non_sanction_question_still_includes_consequence_in_detail():
    from app.services.answer_builder import build_answer
    store = GraphStore(DATA / 'pdp_graph.ttl')
    response = build_answer(store, 'Apa kewajiban menjaga kerahasiaan?', store.provisions['Pasal_36'], [])
    assert 'Konsekuensi:' in response.answer.detail


def test_default_graph_loads_generated_original_text_without_overwriting_summary():
    store = GraphStore(DATA / 'pdp_graph.ttl')
    provision = store.provisions['Pasal_13_ayat_2']
    assert provision.source_text.startswith('Subjek Data Pribadi berhak menggunakan dan mengirimkan')
    assert provision.source_url.startswith('https://jdih.komdigi.go.id/')
    assert len(provision.source_document_sha256) == 64
    assert provision.source_page == 7
    assert provision.verified is False
    assert provision.summary.startswith('Hak menggunakan')
    assert 'Pasal_53_ayat_2' in store.provisions

def test_query_and_explore_include_generated_source():
    from app.services.explore_service import ExploreService
    from app.services.query_worker import evaluate
    from app.core.config import settings
    service=ExploreService(settings.GRAPH_PATH,settings.CONCEPTS_PATH)
    detail=service.detail('Pasal_13_ayat_3')
    assert detail is not None
    assert any(t.predicate.endswith('fullText') for t in detail.triples)
    result=evaluate('PREFIX pdp: <https://pdp-graph.example.org/ontology#> SELECT ?text WHERE { <https://pdp-graph.example.org/data/Pasal_13_ayat_3> pdp:fullText ?text }',settings.GRAPH_PATH,settings.CONCEPTS_PATH)
    assert result['returned_rows']==1


def test_explicit_source_only_ayat_returns_original_text():
    from app.services.ask_service import AskEngine
    from app.services.retriever import Retriever
    store = GraphStore(DATA / 'pdp_graph.ttl')
    response = AskEngine(store, Retriever(store)).answer('Apa isi Pasal 53 ayat (2)?')
    assert response.status == 'answered'
    assert store.provisions['Pasal_53_ayat_2'].source_text in response.answer.lead
    assert 'teks sumber asli' in response.answer.lead
    assert response.source_evidence[0].verified is False


def test_extractive_evidence_includes_emitted_exception():
    from app.services.answer_builder import build_answer
    store = GraphStore(DATA / 'pdp_graph.ttl')
    response = build_answer(store, 'Apa hak mengirimkan data?', store.provisions['Pasal_13_ayat_2'], [])
    assert 'Pasal 15' in response.answer.detail
    assert response.cited_ids == ['Pasal_13_ayat_2', 'Pasal_15_ayat_1']
    assert [e.id for e in response.source_evidence] == response.cited_ids
    assert response.verification_status == 'source_grounded'


def test_article_page_range_preserves_separate_pdf_provenance():
    from app.services.answer_builder import source_evidence
    store = GraphStore(DATA / 'pdp_graph.ttl')
    evidence = source_evidence(store.provisions['Pasal_12_ayat_2'])
    assert evidence.source_pages == [6, 7]
    assert evidence.page_scope == 'containing_article'
    assert evidence.source_page == 6
    assert evidence.page_evidence_url == 'https://jdih.komdigi.go.id/produk_hukum/unduh/id/832/t/undangundang%2Bnomor%2B27%2Btahun%2B2022'
    assert evidence.page_evidence_url != evidence.source_url
    assert len(evidence.page_evidence_sha256) == 64
    assert evidence.page_evidence_sha256 != evidence.source_document_sha256
