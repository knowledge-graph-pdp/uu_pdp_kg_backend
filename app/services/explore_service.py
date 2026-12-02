"""Entity view (Explore): semua data satu ketentuan beserta graf tetangganya."""

import re
from functools import lru_cache

from rdflib import RDF, RDFS, Literal
from rdflib.namespace import DCTERMS

from app.schemas.provision import (
    BabEntry,
    ConceptRef,
    Crumb,
    ExploreEdge,
    ExploreGraph,
    ExploreNode,
    NormDetail,
    PasalEntry,
    ProvisionDetail,
    ProvisionIndex,
    ProvisionRef,
)
from app.services.graph_store import D, PDP, Norm, Provision, _local
from app.services.store import KnowledgeGraph, get_knowledge_graph

LABEL_PATTERN = re.compile(
    r"^\s*pasal\s+(\d+)(?:\s+ayat\s*\(?(\d+)\)?)?(?:\s+huruf\s+([a-z]))?\s*$", re.IGNORECASE
)
MAX_GRAPH_NODES = 40


def _number(value) -> float | None:
    if isinstance(value, Literal):
        try:
            return float(value.toPython())
        except (TypeError, ValueError):
            return None
    return None


class ExploreService:
    def __init__(self, kg: KnowledgeGraph) -> None:
        self.kg = kg
        self.store = kg.store
        graph = self.store.graph
        self.document_label = str(graph.value(D.UU_27_2022, DCTERMS.title) or "UU No. 27 Tahun 2022")
        self.babs: list[tuple[str, str, list[int]]] = []
        self.bab_of_pasal: dict[int, tuple[str, str]] = {}
        for bab in graph.subjects(RDF.type, PDP.Bab):
            ident = _local(bab)
            label = str(graph.value(bab, RDFS.label) or ident)
            numbers = sorted(
                p.number
                for p in (self.store.provisions.get(_local(o)) for o in graph.objects(bab, PDP.hasPart))
                if p is not None and p.kind == "pasal"
            )
            self.babs.append((ident, label, numbers))
            for number in numbers:
                self.bab_of_pasal[number] = (ident, label)
        self.babs.sort(key=lambda item: item[2][0] if item[2] else 999)
        self.pasal_ids = sorted(
            (i for i, p in self.store.provisions.items() if p.kind == "pasal"), key=self.store.sort_key
        )

    # --------------------------------------------------------------- helpers
    def resolve(self, ident: str) -> Provision | None:
        provisions = self.store.provisions
        if ident in provisions:
            return provisions[ident]
        match = LABEL_PATTERN.match(ident.replace("_", " "))
        if match is None:
            return None
        key = f"Pasal_{match.group(1)}"
        if match.group(2):
            key += f"_ayat_{match.group(2)}"
        if match.group(3):
            key += f"_huruf_{match.group(3).lower()}"
        return provisions.get(key)

    def ref(self, provision: Provision, via: Provision | None = None) -> ProvisionRef:
        return ProvisionRef(
            id=provision.id,
            label=provision.label,
            kind=provision.kind,  # type: ignore[arg-type]
            summary=provision.summary or self.preview(provision),
            via=via.label if via is not None else None,
        )

    def preview(self, provision: Provision) -> str:
        if provision.summary:
            return provision.summary
        for part in provision.parts:
            child = self.store.provisions[part]
            if child.summary:
                return child.summary
        return ""

    def scope(self, provision: Provision) -> list[Provision]:
        found = [provision]
        index = 0
        while index < len(found):
            for part in found[index].parts:
                found.append(self.store.provisions[part])
            index += 1
        return found

    def norm_detail(self, norm: Norm, source: Provision) -> NormDetail:
        graph = self.store.graph
        subject = D[norm.id]
        categories = [
            str(graph.value(c, RDFS.label) or _local(c)) for c in graph.objects(subject, PDP.concernsData)
        ]
        return NormDetail(
            id=norm.id,
            kind=norm.kind,
            summary=norm.summary,
            source_id=source.id,
            source_label=source.label,
            actors=norm.actors,
            deadline=norm.deadline,
            data_categories=sorted(categories),
            sanction_type=norm.sanction_type,
            max_prison_years=_number(graph.value(subject, PDP.maxPrisonYears)),
            max_fine_rupiah=_number(graph.value(subject, PDP.maxFineRupiah)),
            max_fine_percent_revenue=_number(graph.value(subject, PDP.maxFinePercentRevenue)),
        )

    def breadcrumb(self, provision: Provision) -> list[Crumb]:
        chain: list[Provision] = []
        current: Provision | None = provision
        while current is not None:
            chain.append(current)
            current = self.store.provisions.get(current.parent) if current.parent else None
        crumbs = [Crumb(id="UU_27_2022", label="UU No. 27 Tahun 2022", kind="dokumen")]
        bab = self.bab_of_pasal.get(provision.number)
        if bab is not None:
            crumbs.append(Crumb(id=bab[0], label=bab[1], kind="bab"))
        crumbs.extend(Crumb(id=p.id, label=p.label, kind=p.kind) for p in reversed(chain))  # type: ignore[arg-type]
        return crumbs

    # ---------------------------------------------------------------- detail
    def detail(self, provision: Provision) -> ProvisionDetail:
        store = self.store
        scope = self.scope(provision)
        scope_ids = {p.id for p in scope}

        def collect(pairs: list[tuple[Provision, Provision]]) -> list[ProvisionRef]:
            seen: dict[str, ProvisionRef] = {}
            for target, source in pairs:
                if target.id in scope_ids or target.id in seen:
                    continue
                seen[target.id] = self.ref(target, source if source.id != provision.id else None)
            return sorted(seen.values(), key=lambda r: store.sort_key(r.id))

        norms: list[NormDetail] = []
        for item in scope:
            for norm in store.norms_of(item):
                norms.append(self.norm_detail(norm, item))

        refers_to = collect([(store.provisions[i], p) for p in scope for i in p.refers_to])
        referred_by = collect([(store.provisions[i], p) for p in scope for i in p.referred_by])
        sanctions = collect([(s, p) for p in scope for s in store.sanctions_for(p)])
        exceptions = collect([(e, p) for p in scope for e in store.exceptions_for(p)])
        exception_pairs: list[tuple[Provision, Provision]] = []
        for norm in store.norms.values():
            owner = store.norm_owner.get(norm.id)
            if owner is None:
                continue
            for target in norm.exceptions:
                if target in scope_ids:
                    exception_pairs.append((store.provisions[owner], store.provisions[target]))
        exception_for = collect(exception_pairs)

        concepts = self.concepts(scope_ids)
        position = self.pasal_ids.index(provision.id) if provision.id in self.pasal_ids else None
        verified_value = store.graph.value(D[provision.id], PDP.verified)
        return ProvisionDetail(
            id=provision.id,
            label=provision.label,
            kind=provision.kind,  # type: ignore[arg-type]
            number=provision.number,
            summary=provision.summary,
            verified=bool(verified_value.toPython()) if isinstance(verified_value, Literal) else False,
            breadcrumb=self.breadcrumb(provision),
            children=[self.ref(store.provisions[i]) for i in provision.parts],
            refers_to=refers_to,
            referred_by=referred_by,
            norms=norms,
            sanctions=sanctions,
            exceptions=exceptions,
            exception_for=exception_for,
            concepts=concepts,
            graph=self.graph(provision, norms, refers_to, referred_by, sanctions, exceptions, exception_for),
            prev_id=self.pasal_ids[position - 1] if position not in (None, 0) else None,
            next_id=(
                self.pasal_ids[position + 1]
                if position is not None and position + 1 < len(self.pasal_ids)
                else None
            ),
        )

    def concepts(self, scope_ids: set[str]) -> list[ConceptRef]:
        totals: dict[str, int] = {}
        for ident in scope_ids:
            for mention in self.kg.mentions_by_provision.get(ident, []):
                totals[mention.concept_id] = totals.get(mention.concept_id, 0) + mention.occurrences
        defined = {c.id for c in self.kg.concepts.values() if scope_ids & set(c.defined_in)}
        result: list[ConceptRef] = []
        for concept_id in set(totals) | defined:
            concept = self.kg.concepts.get(concept_id)
            if concept is None:
                continue
            result.append(
                ConceptRef(
                    id=concept.id,
                    label=concept.label,
                    occurrences=totals.get(concept_id, 0),
                    defined_here=concept_id in defined,
                    broader=[self.kg.concepts[b].label for b in concept.broader if b in self.kg.concepts],
                    wikidata=concept.wikidata,
                )
            )
        result.sort(key=lambda c: (not c.defined_here, -c.occurrences, c.label))
        return result

    def graph(
        self,
        provision: Provision,
        norms: list[NormDetail],
        refers_to: list[ProvisionRef],
        referred_by: list[ProvisionRef],
        sanctions: list[ProvisionRef],
        exceptions: list[ProvisionRef],
        exception_for: list[ProvisionRef],
    ) -> ExploreGraph:
        nodes: dict[str, ExploreNode] = {}
        edges: list[ExploreEdge] = []

        def add(node: ExploreNode) -> bool:
            if node.id in nodes:
                return True
            if len(nodes) >= MAX_GRAPH_NODES:
                return False
            nodes[node.id] = node
            return True

        def link(source: str, target: str, relation: str) -> None:
            if source in nodes and target in nodes:
                edges.append(ExploreEdge(source=source, target=target, relation=relation))

        def prov_node(ref: ProvisionRef) -> ExploreNode:
            short = self.store.short_label(self.store.provisions[ref.id])
            return ExploreNode(id=ref.id, label=short, type=ref.kind, provision_id=ref.id)

        focus = provision.id
        add(ExploreNode(id=focus, label=self.store.short_label(provision), type="focus", provision_id=focus))
        if provision.parent:
            parent = self.store.provisions[provision.parent]
            if add(prov_node(self.ref(parent))):
                link(parent.id, focus, "hasPart")
        # Ayat lebih dulu agar norma bisa digantungkan ke ayat yang menetapkannya.
        for part in provision.parts:
            child = self.store.provisions[part]
            if add(prov_node(self.ref(child))):
                link(focus, child.id, "hasPart")
        for norm in norms:
            node_type = "sanksi" if norm.kind == "Sanksi" else "norm"
            source = self.store.provisions[norm.source_id]
            label = norm.kind if norm.source_id == focus else f"{norm.kind} {self.store.short_label(source)}"
            if add(ExploreNode(id=norm.id, label=label, type=node_type)):
                link(norm.source_id if norm.source_id in nodes else focus, norm.id, "establishesNorm")
                for actor in norm.actors:
                    actor_id = f"actor:{actor}"
                    if add(ExploreNode(id=actor_id, label=actor, type="actor")):
                        link(norm.id, actor_id, "appliesTo")
        for ref in refers_to:
            if add(prov_node(ref)):
                link(focus, ref.id, "refersTo")
        for ref in referred_by:
            if add(prov_node(ref)):
                link(ref.id, focus, "refersTo")
        for ref in sanctions:
            if add(prov_node(ref)):
                link(focus, ref.id, "sanctionedBy")
        for ref in exceptions:
            if add(prov_node(ref)):
                link(focus, ref.id, "hasException")
        for ref in exception_for:
            if add(prov_node(ref)):
                link(ref.id, focus, "hasException")
        unique: dict[tuple[str, str, str], ExploreEdge] = {(e.source, e.target, e.relation): e for e in edges}
        return ExploreGraph(nodes=list(nodes.values()), edges=list(unique.values()))

    # ----------------------------------------------------------------- index
    def index(self) -> ProvisionIndex:
        babs: list[BabEntry] = []
        for ident, label, numbers in self.babs:
            entries = []
            for number in numbers:
                pasal = self.store.provisions.get(f"Pasal_{number}")
                if pasal is None:
                    continue
                preview = self.preview(pasal)
                entries.append(
                    PasalEntry(
                        id=pasal.id,
                        label=pasal.label,
                        number=number,
                        preview=preview[:140] + ("…" if len(preview) > 140 else ""),
                    )
                )
            babs.append(BabEntry(id=ident, label=label, pasal=entries))
        return ProvisionIndex(document=self.document_label, babs=babs)


@lru_cache
def get_explore_service() -> ExploreService:
    return ExploreService(get_knowledge_graph())
