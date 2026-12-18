"""Offline source-to-artifact contract tests using independently read legal passages."""
from pathlib import Path
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('law_pipeline', ROOT / 'scripts/law_pipeline.py')

def pipeline():
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_official_source_preserves_article_13_paragraphs():
    result = pipeline().build(ROOT)
    units = {unit['id']: unit for unit in result['units']}
    assert 'struktur dan/atau format yang lazim digunakan' in units['Pasal_13_ayat_1']['text']
    assert 'berhak menggunakan dan mengirimkan Data Pribadi' in units['Pasal_13_ayat_2']['text']
    assert 'diatur dalam Peraturan Pemerintah.' in units['Pasal_13_ayat_3']['text']
    assert units['Pasal_13']['source_pages'] == [7]


def test_coverage_authentic_breach_notice_and_rdf_provenance():
    from rdflib import Literal
    module = pipeline()
    result = module.build(ROOT)
    units = {u['id']: u for u in result['units']}
    assert [int(u['number']) for u in result['units'] if u['type'] == 'pasal'] == list(range(1,77))
    assert 'paling lambat 3 x 24 (tiga kali dua puluh empat) jam' in units['Pasal_46_ayat_1']['text']
    assert units['Pasal_46_ayat_1_huruf_a']['text'] == 'Subjek Data Pribadi; dan'
    assert units['Pasal_46_ayat_1_huruf_b']['text'] == 'lembaga.'
    assert units['Pasal_46_ayat_2_huruf_b']['text'] == 'kapan dan bagaimana Data Pribadi terungkap; dan'
    assert 'wajib memberitahukan kepada masyarakat' in units['Pasal_46_ayat_3']['text']
    assert units['Pasal_76']['text'] == 'Undang-Undang ini mulai berlaku pada tanggal diundangkan.'
    graph = module.to_rdf(result)
    assert (module.DATA.Pasal_13_ayat_2, module.PDP.legalVerified, Literal(False)) in graph
    assert (module.DATA.Pasal_13_ayat_2, module.PROV.wasDerivedFrom, module.DATA.UU_27_2022_Source_1) in graph
    assert not module.audit(result)['unresolved_references']
    assert all(u['parent_id'] in units or u['parent_id'] == 'UU_27_2022' for u in result['units'])


def test_modified_pdf_extraction_is_rejected(tmp_path):
    import shutil
    import pytest
    shutil.copytree(ROOT / 'data/sources', tmp_path / 'data/sources')
    cached = tmp_path / 'data/sources/uu_27_2022.pdf_pages.json'
    cached.write_text(cached.read_text().replace('Pasal 13', 'Pasal 999'))
    with pytest.raises(ValueError, match='extraction cache hash mismatch'):
        pipeline().build(tmp_path)
