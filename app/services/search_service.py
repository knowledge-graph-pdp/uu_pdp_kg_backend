"""Pencarian teks pasal dengan filter aktor, jenis norma, dan bab.

Filter diterjemahkan menjadi satu query SPARQL atas graf; teks pencarian
diberi peringkat BM25 dari Retriever yang juga dipakai fitur Ask.
"""

import re
from functools import lru_cache

from rdflib import RDF, RDFS

from app.schemas.search import FacetOption, SearchFacets, SearchFilters, SearchHit, SearchResponse
from app.services.graph_store import D, NORM_KINDS, PDP, GraphStore, Provision, _local
from app.services.retriever import Retriever
from app.services.store import get_store
from app.services.sparql import prepare

SAFE_ID = re.compile(r"^[A-Za-z0-9_]+$")
RELATIVE_CUTOFF = 0.2
NORM_WORDS = {
    "sanksi": "Sanksi",
    "pidana": "Sanksi",
    "denda": "Sanksi",
    "kewajiban": "Kewajiban",
    "wajib": "Kewajiban",
    "hak": "Hak",
    "larangan": "Larangan",
    "dilarang": "Larangan",
}
NORM_BONUS = 0.5
NORM_BONUS_FLOOR = 1.0
NORM_PATH = "pdp:establishesNorm|pdp:imposesObligation|pdp:grantsRight|pdp:imposesProhibition"
PREFIXES = (
    "PREFIX pdp: <https://pdp-graph.example.org/ontology#>\n"
    "PREFIX d: <https://pdp-graph.example.org/data/>\n"
)


class InvalidFilter(ValueError):
    pass


class SearchService:
    def __init__(self, store: GraphStore, retriever: Retriever) -> None:
        self.store = store
        self.retriever = retriever
        graph = store.graph
        self.actors = {
            _local(s): str(graph.value(s, RDFS.label) or _local(s)) for s in graph.subjects(RDF.type, PDP.Actor)
        }
        self.babs: dict[str, str] = {}
        self.bab_order: dict[str, int] = {}
        for bab in graph.subjects(RDF.type, PDP.Bab):
            ident = _local(bab)
            self.babs[ident] = str(graph.value(bab, RDFS.label) or ident)
            numbers = [
                p.number for p in (store.provisions.get(_local(o)) for o in graph.objects(bab, PDP.hasPart)) if p
            ]
            self.bab_order[ident] = min(numbers) if numbers else 999
        self.bab_of_pasal: dict[int, str] = {}
        for ident in self.babs:
            for part in graph.objects(D[ident], PDP.hasPart):
                provision = store.provisions.get(_local(part))
                if provision is not None:
                    self.bab_of_pasal[provision.number] = ident

    # ------------------------------------------------------------------ SPARQL
    def build_sparql(self, filters: SearchFilters) -> str:
        lines = [
            "SELECT DISTINCT ?p WHERE {",
            "  VALUES ?type { pdp:Pasal pdp:Ayat }",
            "  ?p a ?type ; pdp:ringkasan ?ringkasan .",
        ]
        if filters.bab:
            lines.append(f"  d:{filters.bab} pdp:hasPart/pdp:hasPart* ?p .")
        if filters.norm_type or filters.actor:
            lines.append(f"  ?p {NORM_PATH} ?norm .")
        if filters.norm_type:
            lines.append(f"  ?norm a pdp:{filters.norm_type} .")
        if filters.actor:
            lines.append(f"  ?norm pdp:appliesTo d:{filters.actor} .")
        lines.append("}")
        return PREFIXES + "\n".join(lines)

    def validate(self, filters: SearchFilters) -> None:
        if filters.actor and (not SAFE_ID.match(filters.actor) or filters.actor not in self.actors):
            raise InvalidFilter(f"Aktor tidak dikenal: {filters.actor}")
        if filters.bab and (not SAFE_ID.match(filters.bab) or filters.bab not in self.babs):
            raise InvalidFilter(f"Bab tidak dikenal: {filters.bab}")

    def candidates(self, sparql: str) -> set[str]:
        return {_local(row[0]) for row in self.store.graph.query(prepare(sparql))}

    # ----------------------------------------------------------------- ranking
    def rank(self, query: str, allowed: set[str]) -> list[tuple[Provision, float | None]]:
        provisions = self.store.provisions
        if not query:
            ordered = sorted(allowed, key=self.store.sort_key)
            return [(provisions[i], None) for i in ordered]

        # Topik di luar UU PDP (hak cipta, GDPR, UU ITE, ...) tidak dicocokkan sebagian
        # lewat kata umum seperti "hak"; perilaku ini sama dengan penolakan di Ask.
        if self.retriever.is_out_of_scope(query):
            return []
        scores: dict[str, float] = {}
        explicit, _ = self.retriever.explicit(query)
        for provision in explicit:
            if provision.id in allowed:
                scores[provision.id] = 1000.0
        for provision, score in self.retriever.search(query, limit=len(self.retriever.doc_ids)):
            if provision.id in allowed:
                scores[provision.id] = max(scores.get(provision.id, 0.0), score)
        phrase = query.lower().strip()
        for ident in allowed:
            if phrase and phrase in provisions[ident].summary.lower():
                scores[ident] = scores.get(ident, 0.0) + 5.0
        # Kata jenis norma ("sanksi", "kewajiban", ...) dicocokkan ke tipe norma di graf,
        # karena teks pasal pidana memakai "pidana"/"denda", bukan kata "sanksi".
        wanted = {NORM_WORDS[w] for w in re.findall(r"[a-z]+", phrase) if w in NORM_WORDS}
        if wanted:
            bonus = max(scores.values(), default=0.0) * NORM_BONUS or NORM_BONUS_FLOOR
            for ident in allowed:
                kinds = {norm.kind for norm in self.store.norms_of(provisions[ident])}
                if kinds & wanted:
                    scores[ident] = scores.get(ident, 0.0) + bonus
        ordered = sorted(scores.items(), key=lambda item: (-item[1], self.store.sort_key(item[0])))
        if ordered:
            # Buang ekor hasil yang hanya cocok pada kata umum (mis. "data").
            floor = ordered[0][1] * RELATIVE_CUTOFF
            ordered = [(i, s) for i, s in ordered if s >= floor]
        return [(provisions[i], round(s, 3)) for i, s in ordered]

    def hit(self, provision: Provision, score: float | None) -> SearchHit:
        norms = self.store.norms_of(provision)
        actors: list[str] = []
        for norm in norms:
            for actor in norm.actors:
                if actor not in actors:
                    actors.append(actor)
        deadline = next((n.deadline for n in norms if n.deadline), None)
        bab = self.bab_of_pasal.get(provision.number)
        return SearchHit(
            id=provision.id,
            label=provision.label,
            kind=provision.kind,  # type: ignore[arg-type]
            number=provision.number,
            bab=self.babs.get(bab) if bab else None,
            summary=provision.summary,
            norm_types=sorted({n.kind for n in norms}),
            actors=actors,
            deadline=deadline,
            score=score,
        )

    def search(self, query: str, filters: SearchFilters, limit: int = 20, offset: int = 0) -> SearchResponse:
        self.validate(filters)
        sparql = self.build_sparql(filters)
        allowed = self.candidates(sparql)
        ranked = self.rank(query.strip(), allowed)
        page = ranked[offset : offset + limit]
        return SearchResponse(
            query=query,
            filters=filters,
            sparql=sparql,
            total=len(ranked),
            results=[self.hit(p, s) for p, s in page],
        )

    # ------------------------------------------------------------------ facets
    def facets(self) -> SearchFacets:
        actor_counts: dict[str, int] = {}
        type_counts: dict[str, int] = {}
        graph = self.store.graph
        for type_uri, kind in NORM_KINDS.items():
            for norm in graph.subjects(RDF.type, type_uri):
                type_counts[kind] = type_counts.get(kind, 0) + 1
                for actor in graph.objects(norm, PDP.appliesTo):
                    key = _local(actor)
                    actor_counts[key] = actor_counts.get(key, 0) + 1
        bab_counts: dict[str, int] = {}
        for provision in self.store.provisions.values():
            if provision.kind == "huruf" or not provision.summary:
                continue
            bab = self.bab_of_pasal.get(provision.number)
            if bab:
                bab_counts[bab] = bab_counts.get(bab, 0) + 1
        return SearchFacets(
            actors=[
                FacetOption(id=i, label=self.actors[i], count=actor_counts.get(i, 0))
                for i in sorted(self.actors, key=lambda a: (-actor_counts.get(a, 0), self.actors[a]))
            ],
            norm_types=[
                FacetOption(id=k, label=k, count=type_counts.get(k, 0)) for k in ("Kewajiban", "Hak", "Larangan", "Sanksi")
            ],
            babs=[
                FacetOption(id=i, label=self.babs[i], count=bab_counts.get(i, 0))
                for i in sorted(self.babs, key=lambda b: self.bab_order[b])
            ],
        )


@lru_cache
def get_search_service() -> SearchService:
    store = get_store()
    return SearchService(store, Retriever(store))
