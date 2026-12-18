import re
from collections import deque
from functools import lru_cache
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, RDF, RDFS, SKOS

from app.core.config import settings
from app.schemas.explore import (
    ExternalReference,
    ExploreEntity,
    ExploreEntityDetail,
    ExploreGraph,
    ExploreGraphEdge,
    ExploreGraphNode,
    ExploreGraphTriple,
    ExploreLink,
    ExploreMention,
    ExploreTriple,
)
from app.services.graph_store import D, PDP, load_source_overlay
from app.services.enrichment import load_enrichment

TYPE_PRIORITY = (
    PDP.Pasal,
    PDP.Ayat,
    PDP.Huruf,
    PDP.Bab,
    PDP.Kewajiban,
    PDP.Hak,
    PDP.Larangan,
    PDP.Sanksi,
    PDP.Actor,
    PDP.DataCategory,
    PDP.Deadline,
    PDP.LegalDocument,
    PDP.Concept,
    SKOS.Concept,
    SKOS.ConceptScheme,
    PDP.Norm,
    PDP.Provision,
)

TYPE_LABELS = {
    "Pasal": "Pasal",
    "Ayat": "Ayat",
    "Huruf": "Huruf",
    "Bab": "Bab",
    "Kewajiban": "Kewajiban",
    "Hak": "Hak",
    "Larangan": "Larangan",
    "Sanksi": "Sanksi",
    "Actor": "Aktor",
    "DataCategory": "Kategori Data",
    "Deadline": "Tenggat",
    "LegalDocument": "Dokumen Hukum",
    "Concept": "Konsep",
    "ConceptScheme": "Skema Konsep",
    "Norm": "Norma",
    "Provision": "Ketentuan",
    "Resource": "Entitas",
}

LABEL_PREDICATES = (RDFS.label, SKOS.prefLabel, DCTERMS.title, DCTERMS.identifier)
SUMMARY_PREDICATES = (PDP.ringkasan, SKOS.definition, RDFS.comment, DCTERMS.description)

PREDICATE_LABELS = {
    PDP.hasPart: "memiliki bagian",
    PDP.partOf: "bagian dari",
    PDP.refersTo: "merujuk",
    PDP.referredBy: "dirujuk oleh",
    PDP.imposesObligation: "mewajibkan",
    PDP.grantsRight: "memberi hak",
    PDP.imposesProhibition: "melarang",
    PDP.establishesNorm: "menetapkan norma",
    PDP.appliesTo: "berlaku untuk",
    PDP.hasDeadline: "memiliki tenggat",
    PDP.hasException: "memiliki pengecualian",
    PDP.isExceptionFor: "pengecualian untuk",
    PDP.sanctionedBy: "disanksi oleh",
    PDP.definedIn: "didefinisikan di",
    PDP.concernsData: "menyangkut data",
    PDP.mentionsConcept: "menyebut konsep",
    PDP.inProvision: "terdapat di ketentuan",
    SKOS.broader: "lebih umum",
    SKOS.narrower: "lebih khusus",
    SKOS.related: "terkait",
    SKOS.inScheme: "dalam skema",
    SKOS.hasTopConcept: "konsep utama",
    SKOS.exactMatch: "padanan eksternal",
}

GRAPH_PREDICATES = frozenset(PREDICATE_LABELS)

GRAPH_CATEGORY_TYPES = (
    (PDP.Kewajiban, "Kewajiban"),
    (PDP.Sanksi, "Sanksi"),
    (PDP.Hak, "Hak"),
    (PDP.Larangan, "Larangan"),
)

GRAPH_CATEGORY_PREDICATES = (
    (PDP.imposesObligation, "Kewajiban"),
    (PDP.grantsRight, "Hak"),
    (PDP.imposesProhibition, "Larangan"),
    (PDP.sanctionedBy, "Sanksi"),
)

DETAIL_SKIP = frozenset(
    {
        RDF.type,
        RDFS.label,
        SKOS.prefLabel,
        SKOS.altLabel,
        SKOS.notation,
        DCTERMS.title,
        PDP.ringkasan,
        PDP.verified,
        PDP.pasalNumber,
        PDP.position,
        PDP.letter,
        PDP.occurrences,
        PDP.mentionsConcept,
        PDP.inProvision,
        PDP.sanksiTipe,
        PDP.maxFineRupiah,
        PDP.maxPrisonYears,
        PDP.maxFinePercentRevenue,
        PDP.fineMultiplier,
        PDP.durationHours,
    }
)

TYPE_BOOST = {
    "LegalDocument": 10,
    "Pasal": 9,
    "Norm": 8,
    "Kewajiban": 8,
    "Hak": 8,
    "Larangan": 8,
    "Sanksi": 8,
    "Ayat": 6,
    "Actor": 6,
    "DataCategory": 6,
    "Concept": 5,
    "Bab": 4,
    "Huruf": 3,
    "Deadline": 3,
    "ConceptScheme": 2,
}

MAX_LINKS = 80
MAX_TRIPLES = 120
MAX_GRAPH_NODES = 40
MAX_GRAPH_EDGES = 80
# Entities that collect many provisions (a chapter, the statute, an actor, a concept...). They are
# shown, but the graph does not walk through them unless they are the centre: their other members
# are siblings rather than relations, and expanding them buries the meaningful links.
HUB_TYPES = frozenset({"Bab", "LegalDocument", "Actor", "Concept", "ConceptScheme", "DataCategory", "Deadline"})


def _local(uri: URIRef) -> str:
    return re.split(r"[/#]", str(uri))[-1]


def _type_name(uri: URIRef) -> str:
    return _local(uri)


class ExploreService:
    def __init__(self, graph_path: Path, concepts_path: Path, enrichment_path: Path | None = None) -> None:
        graph = Graph()
        graph.parse(graph_path, format="turtle")
        load_source_overlay(graph, graph_path)
        graph.parse(concepts_path, format="turtle")
        self.enrichment = load_enrichment(enrichment_path)
        graph += self.enrichment
        self.graph = graph
        self.by_id: dict[str, ExploreEntity] = {}
        self.by_iri: dict[str, ExploreEntity] = {}
        self._build_index()

    def _build_index(self) -> None:
        seen: set[URIRef] = set()
        for type_iri in TYPE_PRIORITY:
            for subject in self.graph.subjects(RDF.type, type_iri):
                if not isinstance(subject, URIRef) or subject in seen:
                    continue
                if not str(subject).startswith(str(D)):
                    continue
                seen.add(subject)
                kind = _type_name(type_iri)
                if kind == "Mention":
                    continue
                label = self._label(subject)
                if not label:
                    continue
                entity = ExploreEntity(
                    id=_local(subject),
                    label=label,
                    type=kind,
                    type_label=TYPE_LABELS.get(kind, "Entitas"),
                    summary=self._summary(subject),
                    verified=self._verified(subject),
                )
                self.by_id[entity.id] = entity
                self.by_iri[str(subject)] = entity

    def _label(self, subject: URIRef) -> str:
        for predicate in LABEL_PREDICATES:
            value = self.graph.value(subject, predicate)
            if isinstance(value, Literal) and str(value).strip():
                return str(value).strip()
        return _local(subject).replace("_", " ")

    def _summary(self, subject: URIRef) -> str | None:
        for predicate in SUMMARY_PREDICATES:
            value = self.graph.value(subject, predicate)
            if isinstance(value, Literal) and str(value).strip():
                return str(value).strip()
        return None

    def _verified(self, subject: URIRef) -> bool | None:
        value = self.graph.value(subject, PDP.verified)
        if isinstance(value, Literal):
            return bool(value.toPython())
        return None

    def _predicate_label(self, predicate: URIRef) -> str:
        return PREDICATE_LABELS.get(predicate, _local(predicate))

    def _entity(self, subject: URIRef) -> ExploreEntity:
        known = self.by_iri.get(str(subject))
        if known is not None:
            return known
        kind = "Resource"
        for type_iri in TYPE_PRIORITY:
            if (subject, RDF.type, type_iri) in self.graph:
                kind = _type_name(type_iri)
                break
        return ExploreEntity(
            id=_local(subject),
            label=self._label(subject),
            type=kind,
            type_label=TYPE_LABELS.get(kind, "Entitas"),
            summary=self._summary(subject),
            verified=self._verified(subject),
        )

    def _resolve(self, identifier: str) -> URIRef | None:
        if identifier.startswith("http://") or identifier.startswith("https://"):
            candidate = URIRef(identifier)
            if str(candidate) in self.by_iri:
                return candidate
            return None
        entity = self.by_id.get(identifier)
        if entity is None:
            return None
        return URIRef(str(D) + entity.id)

    def _triple(self, subject: URIRef, predicate: URIRef, obj: URIRef | Literal) -> ExploreTriple:
        return ExploreTriple(
            subject=str(subject),
            predicate=str(predicate),
            object=str(obj),
            subject_label=self._label(subject),
            predicate_label=self._predicate_label(predicate),
            object_label=self._label(obj) if isinstance(obj, URIRef) else str(obj),
        )

    def search(self, query: str, limit: int) -> list[ExploreEntity]:
        text = query.strip().lower()
        if not text:
            return []
        tokens = [token for token in re.findall(r"[a-z0-9]+", text) if len(token) > 1]
        scored: list[tuple[float, str, ExploreEntity]] = []
        for entity in self.by_id.values():
            label = entity.label.lower()
            ident = entity.id.lower()
            summary = (entity.summary or "").lower()
            haystack = f"{label} {ident} {summary}"
            if label == text:
                score = 120.0
            elif label.startswith(text):
                score = 90.0
            elif text in label:
                score = 70.0
            elif text in ident:
                score = 55.0
            elif text in summary:
                score = 30.0
            elif tokens and all(token in haystack for token in tokens):
                score = 20.0
            else:
                continue
            score += TYPE_BOOST.get(entity.type, 0)
            scored.append((score, entity.label, entity))
        scored.sort(key=lambda item: (-item[0], item[1].casefold()))
        return [entity for _, _, entity in scored[:limit]]

    def _mention_records(
        self,
        subject: URIRef,
    ) -> tuple[list[ExploreMention], list[ExploreTriple]]:
        mention_nodes = {
            mention
            for mention in self.graph.subjects(PDP.mentionsConcept, subject)
            if isinstance(mention, URIRef)
        }
        mention_nodes.update(
            mention
            for mention in self.graph.subjects(PDP.inProvision, subject)
            if isinstance(mention, URIRef)
        )
        mentions: list[ExploreMention] = []
        triples: list[ExploreTriple] = []

        for mention in sorted(mention_nodes, key=str):
            concept = self.graph.value(mention, PDP.mentionsConcept)
            provision = self.graph.value(mention, PDP.inProvision)
            occurrence_value = self.graph.value(mention, PDP.occurrences)
            if not isinstance(concept, URIRef) or not isinstance(provision, URIRef):
                continue
            if str(concept) not in self.by_iri or str(provision) not in self.by_iri:
                continue
            occurrences = 1
            if isinstance(occurrence_value, Literal):
                parsed_occurrences = occurrence_value.toPython()
                if isinstance(parsed_occurrences, int) and parsed_occurrences > 0:
                    occurrences = parsed_occurrences
            mentions.append(
                ExploreMention(
                    id=_local(mention),
                    concept=self._entity(concept),
                    provision=self._entity(provision),
                    occurrences=occurrences,
                )
            )
            triples.append(self._triple(mention, PDP.mentionsConcept, concept))
            triples.append(self._triple(mention, PDP.inProvision, provision))
            if isinstance(occurrence_value, Literal):
                triples.append(self._triple(mention, PDP.occurrences, occurrence_value))

        mentions.sort(
            key=lambda item: (
                item.provision.label.casefold(),
                item.concept.label.casefold(),
                item.id,
            )
        )
        return mentions, triples

    def _external_references(self, subject: URIRef) -> list[ExternalReference]:
        references = []
        graph = self.enrichment
        for mapping in graph.subjects(RDF.subject, subject):
            relation = graph.value(mapping, RDF.predicate)
            target = graph.value(mapping, RDF.object)
            reason = graph.value(mapping, PDP.mappingReason)
            retrieved = graph.value(mapping, DCTERMS.modified)
            source = graph.value(mapping, DCTERMS.source)
            if relation not in (SKOS.closeMatch, SKOS.relatedMatch):
                continue
            if not isinstance(target, URIRef) or re.fullmatch(r"https?://www\.wikidata\.org/entity/Q[1-9][0-9]*", str(target)) is None:
                continue
            if (subject, relation, target) not in graph:
                continue
            if not all(value is not None and str(value).strip() for value in (reason, retrieved, source)):
                continue
            references.append(ExternalReference(
                uri=str(target), label=self._label(target),
                description=self._summary(target),
                aliases=sorted({str(value) for value in graph.objects(target, SKOS.altLabel) if isinstance(value, Literal)}),
                mapping_relation=str(relation), mapping_reason=str(reason),
                retrieved_at=str(retrieved),
                source_url="https://www.wikidata.org/wiki/" + _local(target),
            ))
        return sorted(references, key=lambda reference: (reference.uri, reference.mapping_relation))

    def detail(self, identifier: str) -> ExploreEntityDetail | None:
        subject = self._resolve(identifier)
        if subject is None:
            return None
        entity = self._entity(subject)
        outgoing: list[ExploreLink] = []
        incoming: list[ExploreLink] = []
        triples: list[ExploreTriple] = []
        seen_triples: set[tuple[str, str, str]] = set()

        for predicate, obj in self.graph.predicate_objects(subject):
            key = (str(subject), str(predicate), str(obj))
            if key not in seen_triples and len(triples) < MAX_TRIPLES:
                seen_triples.add(key)
                triples.append(self._triple(subject, predicate, obj))
            if predicate in DETAIL_SKIP or not isinstance(obj, URIRef):
                continue
            if len(outgoing) >= MAX_LINKS:
                continue
            outgoing.append(
                ExploreLink(
                    entity=self._entity(obj),
                    predicate=str(predicate),
                    predicate_label=self._predicate_label(predicate),
                    direction="out",
                )
            )

        for other, predicate in self.graph.subject_predicates(subject):
            key = (str(other), str(predicate), str(subject))
            if key not in seen_triples and len(triples) < MAX_TRIPLES:
                seen_triples.add(key)
                triples.append(self._triple(other, predicate, subject))
            if predicate in DETAIL_SKIP or not isinstance(other, URIRef):
                continue
            if len(incoming) >= MAX_LINKS:
                continue
            incoming.append(
                ExploreLink(
                    entity=self._entity(other),
                    predicate=str(predicate),
                    predicate_label=self._predicate_label(predicate),
                    direction="in",
                )
            )

        mentions, mention_triples = self._mention_records(subject)
        for triple in mention_triples:
            key = (triple.subject, triple.predicate, triple.object)
            if key in seen_triples or len(triples) >= MAX_TRIPLES:
                continue
            seen_triples.add(key)
            triples.append(triple)

        outgoing.sort(key=lambda item: (item.predicate_label, item.entity.label))
        incoming.sort(key=lambda item: (item.predicate_label, item.entity.label))
        triples.sort(
            key=lambda item: (
                item.subject,
                item.predicate,
                item.object,
            )
        )
        return ExploreEntityDetail(
            entity=entity,
            external_references=self._external_references(subject),
            outgoing=outgoing,
            incoming=incoming,
            mentions=mentions,
            triples=triples,
        )

    def _neighbors(self, subject: URIRef) -> list[tuple[URIRef, URIRef, URIRef]]:
        found: list[tuple[URIRef, URIRef, URIRef]] = []
        for s, p, o in self.graph.triples((subject, None, None)):
            if p in GRAPH_PREDICATES and isinstance(s, URIRef) and isinstance(o, URIRef):
                if str(s) in self.by_iri and str(o) in self.by_iri:
                    found.append((s, p, o))
        for s, p, o in self.graph.triples((None, None, subject)):
            if p in GRAPH_PREDICATES and isinstance(s, URIRef) and isinstance(o, URIRef):
                if str(s) in self.by_iri and str(o) in self.by_iri:
                    found.append((s, p, o))
        return sorted(
            set(found),
            key=lambda item: (
                str(item[0]),
                str(item[1]),
                str(item[2]),
            ),
        )

    def _direct_graph_category(self, subject: URIRef) -> str | None:
        types = set(self.graph.objects(subject, RDF.type))
        for category_type, category in GRAPH_CATEGORY_TYPES:
            if category_type in types:
                return category

        for predicate, category in GRAPH_CATEGORY_PREDICATES:
            if any(self.graph.objects(subject, predicate)):
                return category

        for _, obj in self.graph.predicate_objects(subject):
            if not isinstance(obj, URIRef):
                continue
            object_types = set(self.graph.objects(obj, RDF.type))
            for category_type, category in GRAPH_CATEGORY_TYPES:
                if category_type in object_types:
                    return category

        return None

    def _graph_category(self, subject: URIRef) -> str:
        queue: deque[URIRef] = deque([subject])
        visited: set[URIRef] = set()
        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            category = self._direct_graph_category(current)
            if category is not None:
                return category
            parts = sorted(
                (
                    part
                    for part in self.graph.objects(current, PDP.hasPart)
                    if isinstance(part, URIRef)
                ),
                key=str,
            )
            queue.extend(parts)

        return "Netral"

    def _hidden_neighbours(self, node: URIRef, shown: dict[URIRef, int]) -> int:
        """How many directly related entities of this node the graph does not show."""
        related = {o if s == node else s for s, _, o in self._neighbors(node)}
        return len(related - shown.keys())

    def graph_view(self, identifier: str, depth: int) -> ExploreGraph | None:
        center = self._resolve(identifier)
        if center is None:
            return None
        bounded_depth = min(max(depth, 1), 3)
        if self._entity(center).type in HUB_TYPES:
            # A hub's own members are the whole story; a second step would fan out to everything.
            bounded_depth = 1
        levels: dict[URIRef, int] = {center: 0}
        queue: deque[URIRef] = deque([center])
        edges: dict[tuple[str, str, str], tuple[URIRef, URIRef, URIRef]] = {}
        cut: set[URIRef] = set()

        while queue:
            current = queue.popleft()
            level = levels[current]
            if level >= bounded_depth:
                continue
            if current != center and self._entity(current).type in HUB_TYPES:
                continue
            for s, p, o in self._neighbors(current):
                new_nodes = [node for node in (s, o) if node not in levels]
                if len(levels) + len(new_nodes) > MAX_GRAPH_NODES or len(edges) >= MAX_GRAPH_EDGES:
                    cut.update(new_nodes)
                    continue
                for node in new_nodes:
                    levels[node] = level + 1
                    queue.append(node)
                edges.setdefault((str(s), str(p), str(o)), (s, p, o))

        entities = {node: self._entity(node) for node in levels}
        nodes = [
            ExploreGraphNode(
                id=str(node),
                label=entities[node].label,
                type=entities[node].type,
                type_label=entities[node].type_label,
                category=self._graph_category(node),
                level=level,
                hidden=self._hidden_neighbours(node, levels),
            )
            for node, level in levels.items()
        ]
        nodes.sort(key=lambda item: (item.level, item.label))
        graph_edges = [
            ExploreGraphEdge(
                source=str(s),
                target=str(o),
                predicate=str(p),
                label=self._predicate_label(p),
            )
            for s, p, o in edges.values()
        ]
        triples = [
            ExploreGraphTriple(subject=str(s), predicate=str(p), object=str(o))
            for s, p, o in edges.values()
        ]
        return ExploreGraph(
            center=str(center),
            depth=bounded_depth,
            truncated=len(cut - levels.keys()),
            nodes=nodes,
            edges=graph_edges,
            triples=triples,
        )


@lru_cache
def get_explore_service() -> ExploreService:
    return ExploreService(
        graph_path=settings.GRAPH_PATH,
        concepts_path=settings.CONCEPTS_PATH,
        enrichment_path=settings.ENRICHMENT_PATH,
    )
