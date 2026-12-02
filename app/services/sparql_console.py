"""Query console: menjalankan SPARQL baca-saja atas graf UU PDP.

Pengaman:
- hanya SELECT, ASK, CONSTRUCT, DESCRIBE (grammar query rdflib menolak UPDATE);
- klausa FROM / FROM NAMED ditolak, dan SERVICE hanya ke endpoint yang diizinkan
  (default Wikidata) agar server tidak bisa dipakai memanggil URL sembarang;
- batas waktu per query, batas jumlah baris, dan batas query yang berjalan bersamaan.
"""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import lru_cache
from pathlib import Path
from typing import Any

from pyparsing import ParseException
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS, XSD
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parserutils import CompValue

from app.core.config import settings
from app.schemas.sparql import SparqlExample, SparqlResponse, SparqlTerm
from app.services.graph_store import D, PDP
from app.services.store import QueryCancelled, get_knowledge_graph, query_deadline

GRACE_SECONDS = 2.0

NAMESPACES = {
    "pdp": PDP,
    "d": D,
    "rdf": RDF,
    "rdfs": RDFS,
    "owl": OWL,
    "xsd": XSD,
    "skos": SKOS,
    "dcterms": DCTERMS,
}
KINDS = {
    "SelectQuery": "select",
    "AskQuery": "ask",
    "ConstructQuery": "construct",
    "DescribeQuery": "describe",
}
DATA_PREFIX = str(D)


class SparqlError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


def _walk(node: Any):
    if isinstance(node, CompValue):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, dict):
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from _walk(value)


def _term(value: Any, provisions: set[str]) -> SparqlTerm | None:
    if value is None:
        return None
    if isinstance(value, URIRef):
        text = str(value)
        local = text[len(DATA_PREFIX) :] if text.startswith(DATA_PREFIX) else None
        return SparqlTerm(type="uri", value=text, provision_id=local if local in provisions else None)
    if isinstance(value, BNode):
        return SparqlTerm(type="bnode", value=str(value))
    if isinstance(value, Literal):
        return SparqlTerm(
            type="literal",
            value=str(value),
            datatype=str(value.datatype) if value.datatype else None,
            lang=value.language,
        )
    return SparqlTerm(type="literal", value=str(value))


class SparqlConsole:
    def __init__(
        self,
        graph: Graph,
        provisions: set[str],
        timeout: float,
        max_rows: int,
        max_concurrent: int,
        allowed_services: list[str],
    ) -> None:
        self.graph = graph
        self.provisions = provisions
        self.timeout = timeout
        self.max_rows = max_rows
        self.allowed_services = {s.rstrip("/") for s in allowed_services}
        self.executor = ThreadPoolExecutor(max_workers=max_concurrent, thread_name_prefix="sparql")
        self.slots = threading.BoundedSemaphore(max_concurrent)

    def prepare(self, query: str):
        try:
            prepared = prepareQuery(query, initNs=NAMESPACES)
        except ParseException as error:
            raise SparqlError("syntax", f"Sintaks SPARQL tidak valid (baris {error.lineno}, kolom {error.col}): {error.msg}") from error
        except Exception as error:  # rdflib melempar berbagai jenis error saat translate
            raise SparqlError("syntax", f"Query tidak dapat diproses: {error}") from error
        name = prepared.algebra.name
        if name not in KINDS:
            raise SparqlError("forbidden", "Hanya query SELECT, ASK, CONSTRUCT, atau DESCRIBE yang diizinkan.")
        if prepared.algebra.get("datasetClause"):
            raise SparqlError("forbidden", "Klausa FROM / FROM NAMED tidak didukung; query berjalan pada graf UU PDP.")
        for node in _walk(prepared.algebra):
            if node.name == "ServiceGraphPattern":
                target = node.get("term")
                if not isinstance(target, URIRef) or str(target).rstrip("/") not in self.allowed_services:
                    allowed = ", ".join(sorted(self.allowed_services)) or "(tidak ada)"
                    raise SparqlError("forbidden", f"SERVICE hanya boleh ke endpoint berikut: {allowed}.")
        return prepared, KINDS[name]

    def _execute(self, prepared, kind: str) -> SparqlResponse:
        with query_deadline(self.timeout):
            return self._collect(prepared, kind)

    def _collect(self, prepared, kind: str) -> SparqlResponse:
        result = self.graph.query(prepared)
        if kind == "ask":
            return SparqlResponse(kind="ask", boolean=bool(result.askAnswer), row_count=1)
        if kind in ("construct", "describe"):
            columns = ["subject", "predicate", "object"]
            rows: list[list[SparqlTerm | None]] = []
            truncated = False
            for triple in result.graph or []:
                if len(rows) >= self.max_rows:
                    truncated = True
                    break
                rows.append([_term(t, self.provisions) for t in triple])
            return SparqlResponse(kind=kind, columns=columns, rows=rows, row_count=len(rows), truncated=truncated)
        columns = [str(v) for v in (result.vars or [])]
        rows = []
        truncated = False
        for row in result:
            if len(rows) >= self.max_rows:
                truncated = True
                break
            rows.append([_term(value, self.provisions) for value in row])
        return SparqlResponse(kind="select", columns=columns, rows=rows, row_count=len(rows), truncated=truncated)

    def run(self, query: str) -> SparqlResponse:
        prepared, kind = self.prepare(query)
        if not self.slots.acquire(blocking=False):
            raise SparqlError("busy", "Terlalu banyak query yang sedang berjalan. Coba lagi sebentar.")
        started = time.perf_counter()
        try:
            future = self.executor.submit(self._execute, prepared, kind)
        except Exception:
            self.slots.release()
            raise
        # Slot baru dilepas saat thread benar-benar selesai, sehingga query yang
        # melewati batas waktu tetap dihitung dan tidak menumpuk.
        future.add_done_callback(lambda _: self.slots.release())
        timeout_message = f"Query melewati batas waktu {self.timeout:g} detik. Persempit pola atau tambahkan LIMIT."
        try:
            # Pembatalan utama terjadi di dalam thread (DeadlineGraph); batas di sini
            # hanya cadangan bila evaluasi macet di luar pengambilan triple.
            response = future.result(timeout=self.timeout + GRACE_SECONDS)
        except (FutureTimeout, QueryCancelled) as error:
            raise SparqlError("timeout", timeout_message) from error
        except SparqlError:
            raise
        except Exception as error:
            raise SparqlError("execution", f"Query gagal dijalankan: {error}") from error
        response.elapsed_ms = int((time.perf_counter() - started) * 1000)
        return response


HEADER = re.compile(r"^#\s*(title|description):\s*(.+)$", re.IGNORECASE)


def load_examples(directory: Path) -> list[SparqlExample]:
    examples: list[SparqlExample] = []
    if not directory.exists():
        return examples
    for path in sorted(directory.glob("*.rq")):
        text = path.read_text(encoding="utf-8")
        meta: dict[str, str] = {}
        for line in text.splitlines():
            match = HEADER.match(line.strip())
            if match:
                meta[match.group(1).lower()] = match.group(2).strip()
        examples.append(
            SparqlExample(
                id=path.stem,
                title=meta.get("title", path.stem),
                description=meta.get("description", ""),
                query=text.strip() + "\n",
            )
        )
    return examples


@lru_cache
def get_console() -> SparqlConsole:
    kg = get_knowledge_graph()
    return SparqlConsole(
        kg.graph,
        set(kg.store.provisions),
        settings.SPARQL_TIMEOUT_SECONDS,
        settings.SPARQL_MAX_ROWS,
        settings.SPARQL_MAX_CONCURRENT,
        settings.SPARQL_ALLOWED_SERVICES,
    )


@lru_cache
def get_examples() -> list[SparqlExample]:
    return load_examples(settings.QUERIES_DIR)
