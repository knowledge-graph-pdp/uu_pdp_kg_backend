# Source-grounded completion validation — 18 December 2026

## Implemented

- Reproducible official UU text → structured JSON → RDF pipeline, committed raw sources, hashes, generated artifacts and extraction audit. See [pipeline instructions](law-source-pipeline.md).
- Original-text sidecar loaded by Ask, Explore and Query. Source-only provisions remain available even where legacy semantic annotations are absent.
- Actual LLM/extractive/fallback modes, actual sent context IDs, validated citation IDs and source evidence returned by Ask. Frontend displays the mode, original text, source links and honest review status.
- Corrected Pasal 13 hierarchy/norms/concept mentions and 12 affected QA answers. Review flags remain false. See [data limitations](source-runtime-consistency.md).

## Real-provider checks

The supplied Groq `llama-3.3-70b-versatile` model returned `model_not_found`. Local ignored `.env` uses the available `openai/gpt-oss-120b` model instead. Credentials are not committed.

The explicit Pasal 46 smoke test succeeded with `generation_mode=llm`. Five representative prompts were then run with 35-second spacing: CQ1, CQ3, CQ4 and CQ5 used LLM generation; CQ2 returned an explicit `fallback` with reason `http`. Separate diagnosis during this session observed Groq HTTP 429 `rate_limit_exceeded` (8,000 tokens/minute). The saved report deliberately preserves the failed provider request; its safe `http` reason alone does not identify a particular HTTP code. The out-of-scope copyright question was refused locally. See [raw results](live-llm-validation.json).

A browser check through the local frontend also successfully answered “Jelaskan Pasal 46 ayat (1).” with the LLM label, two original-source passages, official HTML/PDF links and “belum terverifikasi” review status.

Reproduce against your own configured provider (incurs provider usage):

```sh
.venv/bin/python scripts/smoke_llm.py
.venv/bin/python scripts/evaluate_live_llm.py --interval 60 --output /tmp/pdp-live-results.json
```

The evaluator exits nonzero if an in-scope case falls back, lacks citations, or cites IDs outside its sent context. These are integration checks, not independent legal correctness grading or exhaustive competency-question coverage.

## Remaining boundaries

- Source transcription covers all 76 articles; complete semantic annotation and human legal review are separate work. The legacy graph comparison still exposes 114 source units absent from that original annotation layer. Runtime source coverage does not invent norms for those units.
- Source is the original 2022 instrument, not consolidated current law. The documented Pasal 53 constitutional-court change remains a current-law limitation.
- A source citation does not prove semantic entailment. Numeric/citation checks and fallback reduce some errors but cannot guarantee zero hallucinations.
- Provider quotas can trigger fallback; the frontend identifies this rather than calling it LLM generation.

## Offline checks

Backend full suite: 129 passed (one existing Starlette/httpx deprecation warning). Frontend provenance, external-reference and graph-layout checks passed, along with TypeScript and production build. Pipeline reproducibility and source consistency checks are included in the backend tests. The explicit legacy-versus-source CLI intentionally exits nonzero for incomplete legacy coverage; it is not a claim that every source unit has semantic annotations.
