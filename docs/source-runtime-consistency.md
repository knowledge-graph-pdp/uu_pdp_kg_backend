# Source and runtime consistency

Runtime summaries (`pdp:ringkasan`) remain distinct from extracted original text (`pdp:fullText`). Source evidence requires text, source URL and document hash; it does not assert legal verification. Existing `pdp:verified false` statements remain false. Response `source_grounded` describes provenance coverage, not present-day applicability or legal review. Summary-only records are reported explicitly.

## Corrected Pasal 13

[JDIH Kemkomdigi, UU 27/2022](https://jdih.komdigi.go.id/produk_hukum/view/id/832/t/crc32/) was consulted for Pasal 13 and 15. Pasal 13(1) covers obtaining/using data in an ordinary or electronically readable format. Pasal 13(2) separately covers sending data to another controller subject to secure communication. Pasal 13(3) delegates further regulation for (2). The old summary conflated (1) and (2); the graph lacked (2) and (3). Norm_13_1 was narrowed, Norm_13_2 and both provisions were added, Pasal 15 exception links now include (2). The portability concept mention moved to (2); controller/data/right summary-derived mentions were added there. Concept counts remain summary annotations, not audited exact source token counts.

QA content answers in group `isi_Pasal_13_ayat_1` were narrowed to obtaining/using data; reference answers in group `rujuk_Pasal_15_ayat_1` now include Pasal 13(2). These targeted corrections follow the source and graph changes. Unrelated QA gold labels have not been audited or silently rewritten.

## Current-law limitation

The extracted 2022 instrument is not a consolidated current-law dataset. [MK decision 151/PUU-XXII/2024](https://www.mkri.id/perkara/persidangan/putusan?jenis=PUU&search=151%2FPUU-XXII%2F2024) changes interpretation of the conjunction in Pasal 53(1)(b) to “dan/atau”. [MK's annotated instrument](https://s.mkri.id/public/content/infoumum/undang/pdf/Anotasi_151_UU%20No.%2027%20thn%202022%20PDP%20-hype.pdf) dates this to 30 July 2025. The original transcript must not be presented as consolidated law or marked legally verified. Other subsequent changes have not been comprehensively audited.

## Offline validation

From the backend directory:

```sh
.venv/bin/pytest tests/test_source_consistency.py -q
.venv/bin/python -m app.services.source_consistency
# Compare a separately generated source RDF without merging it into the graph:
.venv/bin/python -m app.services.source_consistency --source data/generated/uu_27_2022.ttl
```

The report exposes dangling RDF links before GraphStore runtime filtering hides them, and missing provision IDs relative to a supplied source artifact. A nonzero exit means one of these structural checks failed; zero never means legal verification. The source path must match the actual pipeline artifact path.

The default `pdp_graph.ttl` runtime loads its `generated/uu_27_2022.ttl` sidecar automatically, preserving summaries while adding original-text structure. Custom fixture graph filenames do not implicitly load it. `GraphStore(..., load_sources=False)` and the validation report inspect the legacy graph in isolation so missing source units remain visible.

Responses preserve the full `source_pages` range and `page_scope`; `source_page` remains the first page for compatibility. `page_evidence_url` and `page_evidence_sha256` identify the PDF that supplies page locations, separately from HTML transcription provenance. `containing_article` locates the entire article and does not claim precise ayat alignment. Extractive `cited_ids` and evidence also include every exception provision named in answer detail (up to three).
