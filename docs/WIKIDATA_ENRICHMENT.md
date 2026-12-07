# Wikidata snapshot enrichment

Six curated suggestions augment local concepts in `data/pdp_enrichment.ttl`. They do not establish legal equivalence or change `pdp:verified`. Full public entity JSON is retained under `data/wikidata/raw/`; `manifest.json` records retrieval time, mapping relations, and individual reasons. Wikidata revision IDs and entity modification dates are preserved. Missing Indonesian labels are left missing; no translations are invented.

| Local concept | Wikidata | Relation | Snapshot revision |
|---|---|---|---|
| DataPribadi | Q3702971 personal data | closeMatch | 2551201669 |
| Pengendali | Q59859818 data controller | closeMatch | 2351509591 |
| Prosesor | Q125537652 data processor (GDPR legal term) | closeMatch | 2534943183 |
| Portabilitas | Q25325217 data portability | relatedMatch | 2551170606 |
| Persetujuan | Q231043 consent | relatedMatch | 2568225762 |
| Keamanan | Q189900 information security | relatedMatch | 2576333483 |

Identifiers were checked using official Wikidata entity search and the actual entity JSON, including descriptions. In particular, Q3933473 is a profession and was rejected for the legal processor role. Snapshots come from `https://www.wikidata.org/wiki/Special:EntityData/<QID>.json`.

## Reproduction

From the backend directory, with requirements installed:

```sh
.venv/bin/python scripts/enrich_wikidata.py
.venv/bin/python -m pytest tests/test_enrichment_pipeline.py -q
```

The default build is entirely offline. RDF triple sets reproduce exactly from committed snapshots; Turtle ordering is not part of the contract. `--fetch` explicitly refreshes all public JSON using curl with system certificate verification, records a new UTC retrieval time, and regenerates RDF. Review changed entity meanings and reasons before accepting a refreshed snapshot. Application startup never fetches Wikidata.

External nodes use `rdfs:label`, `dcterms:description`, and `skos:altLabel` for available `id` and `en` values. Each `d:Mapping_<Concept>` is a `pdp:ExternalMapping` record with `rdf:subject/predicate/object`, `pdp:mappingReason`, integer `pdp:sourceRevision`, `dcterms:source`, and retrieval time in `dcterms:modified`. The external node's own `dcterms:modified` is Wikidata's entity modification time. No external triples are copied into local concept labels or the statute graph.

## Selective concept and Mention audit

Status: **source-compared suggestions; no human legal verification**. This is an audit of six concepts, their existing hierarchy and generated Mention associations, not validation of the entire law or current case law.

The official [Komdigi JDIH law text](https://jdih.komdigi.go.id/produk_hukum/view/id/832/t/undangundang%2Bnomor%2B27%2Btahun%2B2022) was checked on 2026-12-07 for Pasal 1, 4, 13, 20-24, 35-39 and 51. The [BPK record](https://peraturan.bpk.go.id/Details/229798/uu-no-27-tahun-2022) also identifies subsequent constitutional review; this work does not determine its implications. Official HTML has transcription/formatting defects, so production corrections should also consult the signed PDF.

| Concept | Current hierarchy | Mention rows | Finding |
|---|---|---:|---|
| DataPribadi | top concept, narrower DataSpesifik/DataUmum | 56 | Pasal 1 and Pasal 4 support the topic and split. Alias `data` is broader than personal data, so lexical counts can overmatch. |
| Pengendali | top concept | 44 | Pasal 1 definition and Pasal 51 role distinguish controller from processor; keep separate. |
| Prosesor | top concept | 9 | Pasal 51 ayat 1 association matches processing under controller instructions. |
| Portabilitas | broader Hak | 1 | **Coverage defect:** only Pasal_13_ayat_1 exists; its summary combines ayat 1 and 2. Ayat 2 and 3 nodes and their Mention coverage are absent. Repair requires splitting summary, norms, and associations together. |
| Persetujuan | broader Pemrosesan | 14 | Hierarchy is topical, not a strict subtype relation: consent is a processing basis. Review whether skos:related is preferable before changing the shared taxonomy. |
| Keamanan | top concept | 5 (was 7) | Pasal 35/38/39 associations concern safeguards; Removed Mention_70 and Mention_289: Pasal 15 and 50 concern national-security exceptions, not data safeguards. |

Mention counts above count rows, not summed `pdp:occurrences`. Every existing Mention `pdp:inProvision` target resolves in the base graph (zero dangling targets). Occurrences are produced against local summaries: for example Keamanan at Pasal 35 has count 3 because the summary contains security/protection wording. They are **not** verified frequencies in the authoritative statute. A resolved target does not prove a semantically correct association.

Only two demonstrably false-positive Mention records were removed. Base concepts, hierarchy, norms, statute text, and `verified` flags remain unchanged. Consent broader Pemrosesan remains because SKOS broader is used throughout this taxonomy for topical organization (including Retensi, TransferData and PenilaianDampak), rather than exclusively type subsumption. Changing only consent would assume an undocumented taxonomy policy. The missing portability coverage needs coordinated source-backed repair; remaining hierarchy and lexical disambiguation choices need explicit review. External mappings retain their independent provenance and cannot upgrade these records' legal status.
