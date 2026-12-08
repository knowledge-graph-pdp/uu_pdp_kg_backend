"""Thread-safe SPARQL parsing for in-process queries.

rdflib parses SPARQL with pyparsing, which works out each parse action's arity on its first
call and caches it process-wide. Concurrent first calls (e.g. the Search page requesting
/search and /search/facets at once) can cache the wrong arity, after which every parse fails
with ``TypeError: <lambda>() missing 1 required positional argument``. Parsing is cheap, so all
in-process parsing goes through one lock; evaluation of the prepared query runs outside it.
"""
import threading
from collections.abc import Mapping
from typing import Any

from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.sparql import Query

_PARSE_LOCK = threading.Lock()


def prepare(query: str, init_ns: Mapping[str, Any] | None = None) -> Query:
    with _PARSE_LOCK:
        return prepareQuery(query, initNs=dict(init_ns or {}))
