"""Satu sumber graf untuk semua fitur (ask, search, explore, query console)."""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache

from rdflib import Graph, Literal, Namespace, RDF, URIRef
from rdflib.namespace import SKOS
from rdflib.plugins import sparql as rdflib_sparql

from app.core.config import settings
from app.services.graph_store import PDP, GraphStore, _local

# Jangan biarkan klausa FROM / FROM NAMED mengunduh graf dari URL mana pun.
rdflib_sparql.SPARQL_LOAD_GRAPHS = False

WIKIDATA = Namespace("http://www.wikidata.org/entity/")

_deadline = threading.local()
_CHECK_EVERY = 128


class QueryCancelled(Exception):
    """Dilempar dari dalam evaluasi SPARQL saat batas waktu query terlewati."""


@contextmanager
def query_deadline(seconds: float) -> Iterator[None]:
    """Pasang batas waktu untuk evaluasi query di thread ini."""
    _deadline.at = time.monotonic() + seconds
    try:
        yield
    finally:
        _deadline.at = None


class DeadlineGraph(Graph):
    """Graph yang menghentikan evaluasi SPARQL begitu batas waktu thread terlewati.

    Seluruh evaluasi BGP dan property path di rdflib mengambil data lewat
    ``triples()``, sehingga pemeriksaan di sini benar-benar membatalkan query
    alih-alih membiarkan thread terus berjalan setelah timeout.
    """

    def triples(self, triple):  # type: ignore[override]
        deadline = getattr(_deadline, "at", None)
        if deadline is None:
            yield from super().triples(triple)
            return
        if time.monotonic() > deadline:
            raise QueryCancelled
        for index, item in enumerate(super().triples(triple)):
            if index % _CHECK_EVERY == 0 and time.monotonic() > deadline:
                raise QueryCancelled
            yield item


@dataclass
class Concept:
    id: str
    label: str
    notation: str | None = None
    broader: list[str] = field(default_factory=list)
    wikidata: list[str] = field(default_factory=list)
    defined_in: list[str] = field(default_factory=list)


@dataclass
class Mention:
    concept_id: str
    provision_id: str
    occurrences: int


class KnowledgeGraph:
    """GraphStore ditambah anotasi konsep SKOS dan graf gabungan untuk SPARQL."""

    def __init__(self, store: GraphStore, concepts: Graph) -> None:
        self.store = store
        merged = DeadlineGraph()
        for prefix, namespace in store.graph.namespaces():
            merged.bind(prefix, namespace, override=False)
        for triple in store.graph:
            merged.add(triple)
        for triple in concepts:
            merged.add(triple)
        self.graph = merged
        self.concepts: dict[str, Concept] = {}
        self.mentions_by_provision: dict[str, list[Mention]] = {}
        self._load_concepts(merged)

    def _load_concepts(self, graph: Graph) -> None:
        subjects = set(graph.subjects(RDF.type, SKOS.Concept)) | set(graph.subjects(RDF.type, PDP.Concept))
        for subject in subjects:
            ident = _local(subject)
            label = graph.value(subject, SKOS.prefLabel)
            notation = graph.value(subject, SKOS.notation)
            self.concepts[ident] = Concept(
                id=ident,
                label=str(label) if isinstance(label, Literal) else ident.replace("Concept_", ""),
                notation=str(notation) if notation is not None else None,
                broader=sorted(_local(o) for o in graph.objects(subject, SKOS.broader)),
                wikidata=sorted(
                    str(o)
                    for o in graph.objects(subject, SKOS.exactMatch)
                    if isinstance(o, URIRef) and str(o).startswith(str(WIKIDATA))
                ),
                defined_in=sorted(_local(o) for o in graph.objects(subject, PDP.definedIn)),
            )
        for mention in graph.subjects(RDF.type, PDP.Mention):
            provision = graph.value(mention, PDP.inProvision)
            concept = graph.value(mention, PDP.mentionsConcept)
            if provision is None or concept is None:
                continue
            occurrences = graph.value(mention, PDP.occurrences)
            item = Mention(
                concept_id=_local(concept),
                provision_id=_local(provision),
                occurrences=int(occurrences) if occurrences is not None else 1,
            )
            self.mentions_by_provision.setdefault(item.provision_id, []).append(item)


@lru_cache
def get_store() -> GraphStore:
    return GraphStore(settings.GRAPH_PATH)


@lru_cache
def get_knowledge_graph() -> KnowledgeGraph:
    concepts = Graph()
    if settings.CONCEPTS_PATH.exists():
        concepts.parse(settings.CONCEPTS_PATH, format="turtle")
    return KnowledgeGraph(get_store(), concepts)
