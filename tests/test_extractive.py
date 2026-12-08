from app.core.config import settings
from app.services.ask_service import AskEngine
from app.services.graph_store import GraphStore
from app.services.retriever import Retriever

_store = GraphStore(settings.GRAPH_PATH)
ENGINE = AskEngine(_store, Retriever(_store))


def _pasal(response):
    return [b.label for b in response.legal_basis if b.kind == "pasal"]


def _sanksi(response):
    return [b.label for b in response.legal_basis if b.kind == "sanksi"]


def test_sanctioned_conduct_is_cited_with_its_penalty():
    response = ENGINE.answer(
        "Korporasi melakukan pelanggaran pidana pemalsuan data. Berapa maksimum dendanya?"
    )
    assert response.status == "answered"
    assert _pasal(response)[0] == "Pasal 66"
    assert {"Pasal 70 ayat (2)", "Pasal 70 ayat (3)"} <= set(_pasal(response))
    assert _sanksi(response) == ["Sanksi: Pasal 68"]


def test_prohibition_question_keeps_its_primary():
    response = ENGINE.answer(
        "Seorang karyawan menjual data pelanggan ke pihak lain tanpa izin. Apa ancaman pidananya?"
    )
    assert _pasal(response)[0] == "Pasal 65 ayat (2)"
    assert _sanksi(response) == ["Sanksi: Pasal 67 ayat (2)"]


def test_sanction_question_without_conduct_does_not_pull_in_a_prohibition():
    response = ENGINE.answer("Berapa maksimum pidana denda untuk korporasi?")
    assert response.status == "answered"
    assert not any(label.startswith(("Pasal 65", "Pasal 66")) for label in _pasal(response))


def test_sanction_question_leads_with_the_attached_sanction():
    response = ENGINE.answer(
        "Apa sanksi jika pengendali tidak memberitahu kegagalan pelindungan data?"
    )
    assert response.status == "answered"
    sanction = _sanksi(response)[0].removeprefix("Sanksi: ")
    assert sanction in response.answer.lead
    assert sanction in response.answer.highlights
    assert "sanksi" in response.answer.lead.lower()
    # The consequence is stated once, in the lead, not repeated in the detail.
    assert "Konsekuensi:" not in response.answer.detail


def test_non_sanction_question_keeps_plain_lead():
    response = ENGINE.answer("Berapa lama batas waktu pemberitahuan kebocoran data pribadi?")
    assert response.status == "answered"
    assert "dikenai sanksi" not in response.answer.lead


def test_compensation_wording_reaches_the_damages_provision():
    for question in [
        "apakah korban bisa mendapatkan kompensasi jika terjadi kebocoran data?",
        "bisakah subjek data menuntut ganti rugi?",
    ]:
        response = ENGINE.answer(question)
        assert response.status == "answered", question
        assert "Pasal 12 ayat (1)" in _pasal(response), (question, _pasal(response))
