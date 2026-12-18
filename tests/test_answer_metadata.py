"""Transport mocks verify mode reporting; these are not live-provider tests."""
import json

import httpx
import pytest

from tests.test_llm_pipeline import GOOD, QUESTION, make_engine, scripted


def test_success_reports_actual_context_and_citations():
    seen = []
    handler = scripted(GOOD)

    def capture(request):
        body = json.loads(request.content)
        if "KONTEKS:" in body["messages"][1]["content"]:
            seen.append(body["messages"][1]["content"])
        return handler(request)

    response = make_engine(capture).answer(QUESTION)
    assert response.generation_mode == "llm"
    assert response.fallback_reason is None
    assert response.cited_ids == GOOD["cited_ids"]
    assert response.context_ids
    assert all(f"[{ident}]" in seen[0] for ident in response.context_ids)
    assert set(response.cited_ids) <= set(response.context_ids)
    assert {e.id for e in response.source_evidence} == set(response.cited_ids)


@pytest.mark.parametrize("change", [
    {"lead": "Pasal 46 mewajibkan pemberitahuan dalam 72 jam."},
    {"primary_id": "Pasal_99"},
    {"cited_ids": ["Pasal_99"]},
    {"cited_ids": []},
    {"cited_ids": ["Pasal_46_ayat_2"]},
    {"lead": "Pasal 99 mengatur ini."},
])
def test_invalid_evidence_or_numbers_are_explicit_fallback(change):
    response = make_engine(scripted({**GOOD, **change})).answer(QUESTION)
    assert response.generation_mode == "fallback"
    assert response.fallback_reason == "validation"
    assert "72 jam" not in response.answer.lead
    assert "Pasal 99" not in response.answer.lead


def test_transport_failure_has_safe_reason():
    def handler(request):
        raise httpx.ConnectError("SECRET PROVIDER DETAIL")

    response = make_engine(handler).answer(QUESTION)
    assert response.generation_mode == "fallback"
    assert response.fallback_reason == "network"
    assert "SECRET" not in response.model_dump_json()


def test_no_key_is_reported_as_extractive(monkeypatch):
    from app.core.config import Settings
    from app.services import ask_service

    monkeypatch.setattr(ask_service, "settings", Settings(_env_file=None, LLM_API_KEY=None))
    ask_service.get_engine.cache_clear()
    try:
        response = ask_service.get_engine().answer("Jelaskan Pasal 46 ayat (1).")
    finally:
        ask_service.get_engine.cache_clear()
    assert response.generation_mode == "extractive"
    assert response.fallback_reason is None
    assert response.context_ids == []


def test_nontext_provider_content_is_parse_fallback():
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": None}}]})

    response = make_engine(handler).answer(QUESTION)
    assert response.generation_mode == "fallback"
    assert response.fallback_reason == "parse"


def test_budget_before_request_has_no_sent_context():
    response = make_engine(scripted(GOOD), LLM_TOTAL_BUDGET_SECONDS=0.5).answer("Jelaskan Pasal 46 ayat (1).")
    assert response.generation_mode == "fallback"
    assert response.fallback_reason == "timeout"
    assert response.context_ids == []

def test_cited_article_can_name_its_explicit_cross_reference():
    from app.core.config import settings
    from app.services.graph_store import GraphStore
    from app.services.context import build_context
    from app.services.answer_builder import build_answer
    from app.services.llm_answerer import LLMAnswerer
    store=GraphStore(settings.GRAPH_PATH)
    context,allowed=build_context(store,['Pasal_50'],12)
    data={'status':'answered','primary_id':'Pasal_50','cited_ids':['Pasal_50'],'lead':'Berdasarkan UU No. 27 Tahun 2022, Pasal 50 merujuk Pasal 30.','detail':'','highlights':[]}
    result=LLMAnswerer(store,None).compose(build_answer(store,'rujukan',store.provisions['Pasal_50'],[]),data,allowed,context)
    assert result is not None
    assert result.cited_ids==['Pasal_50']
