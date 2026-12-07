# Read-only query API

Run `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000`.

- POST /api/v1/query with JSON {"query":"ASK {?s ?p ?o}"}.
- GET /api/v1/query/examples provides five CQ examples.
- Graph source: GRAPH_PATH plus CONCEPTS_PATH. No LLM calls.
- Limits: 20,000 input characters; 200 SELECT rows; 2 MB serialized response; one active worker per server process; 10-second worker deadline including startup/loading and IPC.
- HTTP 400: malformed or disallowed query; 422: input validation; 429: busy; 504: timeout; 500: execution failure.
- SELECT bindings preserve URI/literal/bnode, datatype, language and unbound null. Recognized entities include an Explore ID. ASK returns boolean with null returned_rows.
- Only SELECT/ASK; dataset clauses, SERVICE and updates are rejected. Worker is terminated and joined on timeout.

Verification: `.venv/bin/python -m pytest -q`. Browser checks: run all examples, ASK, empty query results, syntax error, links to Explore and narrow layout. Limits are per server process, not a global cross-instance quota. Public production hardening/authentication is outside this feature.
