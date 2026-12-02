# UU PDP KG Backend

Backend FastAPI untuk PDP-Graph: graf norma UU No. 27 Tahun 2022 (Pelindungan Data Pribadi)
yang dipakai untuk Ask (GraphRAG), Search, Explore (entity view), dan Query console (SPARQL).

Graf dimuat ke memori dengan rdflib saat start (`data/pdp_graph.ttl` + `data/pdp_concepts.ttl`),
sehingga tidak butuh triple store terpisah.

## Menjalankan

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # isi LLM_API_KEY bila ingin jawaban Ask lewat LLM
uvicorn app.main:app --reload # http://localhost:8000/docs
```

Atau dengan Docker: `docker compose up --build`.

## Endpoint (`/api/v1`)

| Method | Path | Fitur |
| :- | :- | :- |
| GET | `/health` | Health check |
| POST | `/ask` | Tanya jawab kepatuhan dengan sitasi pasal (GraphRAG, fallback ekstraktif) |
| GET | `/search?q=&actor=&norm_type=&bab=&limit=&offset=` | Pencarian pasal; filter diterjemahkan ke SPARQL (dikembalikan di field `sparql`) |
| GET | `/search/facets` | Daftar aktor, jenis norma, dan bab untuk filter |
| GET | `/provisions` | Indeks Bab → Pasal untuk navigasi |
| GET | `/provisions/{id}` | Entity view satu pasal/ayat: hierarki, rujukan masuk/keluar, norma, sanksi, pengecualian, konsep, graf tetangga. `id` boleh `Pasal_46_ayat_1` atau `Pasal 46 ayat (1)` |
| POST | `/sparql` | Query console baca-saja (SELECT/ASK/CONSTRUCT/DESCRIBE) |
| GET | `/sparql/examples` | Contoh query competency question dari `data/queries/*.rq` |
| GET | `/validate` | Laporan validasi SHACL (`data/shapes.ttl`) |

### Pengaman query console

- Hanya query baca; UPDATE ditolak oleh parser.
- `FROM` / `FROM NAMED` ditolak dan pemuatan graf jarak jauh dimatikan.
- `SERVICE` hanya ke endpoint di `SPARQL_ALLOWED_SERVICES` (default Wikidata).
- Batas waktu `SPARQL_TIMEOUT_SECONDS` benar-benar membatalkan evaluasi (lihat `DeadlineGraph`),
  maksimum `SPARQL_MAX_ROWS` baris, dan maksimum `SPARQL_MAX_CONCURRENT` query bersamaan.

## Data

| File | Isi |
| :- | :- |
| `data/pdp_graph.ttl` | Graf internal UU PDP (struktur, norma, aktor, tenggat, sanksi, rujukan) |
| `data/pdp_concepts.ttl` | Skema konsep SKOS dan anotasi Mention |
| `data/shapes.ttl` | Shape SHACL untuk validasi konsistensi |
| `data/queries/*.rq` | Query competency question (header `# title:` dan `# description:`) |
| `data/eval/pdp_qa.jsonl` | QA evaluasi |

## Tes dan evaluasi

```bash
pytest -q                          # unit + API test
python scripts/validate_shacl.py   # validasi SHACL, exit 1 bila ada pelanggaran
python scripts/eval_ask.py         # akurasi sitasi Ask pada QA evaluasi
```
