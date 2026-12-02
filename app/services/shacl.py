"""Validasi SHACL atas graf gabungan (graf UU PDP + anotasi konsep)."""

from functools import lru_cache

from pyshacl import validate
from rdflib import Graph, Namespace, RDF, URIRef

from app.core.config import settings
from app.schemas.validation import ValidationReport, Violation
from app.services.store import get_knowledge_graph

SH = Namespace("http://www.w3.org/ns/shacl#")


def _short(graph: Graph, node) -> str | None:
    if node is None:
        return None
    if isinstance(node, URIRef):
        try:
            return graph.namespace_manager.normalizeUri(node)
        except Exception:
            return str(node)
    return str(node)


def run_validation(data: Graph, shapes: Graph) -> ValidationReport:
    conforms, report, _ = validate(data, shacl_graph=shapes, inference="none", advanced=False)
    violations: list[Violation] = []
    for result in report.subjects(RDF.type, SH.ValidationResult):
        message = report.value(result, SH.resultMessage)
        violations.append(
            Violation(
                focus=_short(data, report.value(result, SH.focusNode)) or "",
                path=_short(data, report.value(result, SH.resultPath)),
                value=_short(data, report.value(result, SH.value)),
                shape=_short(shapes, report.value(result, SH.sourceShape)),
                message=str(message) if message is not None else "Pelanggaran batasan SHACL.",
            )
        )
    violations.sort(key=lambda v: (v.shape or "", v.focus))
    node_shapes = len(set(shapes.subjects(RDF.type, SH.NodeShape)))
    return ValidationReport(conforms=bool(conforms), shapes=node_shapes, violations=violations)


def load_shapes() -> Graph:
    shapes = Graph()
    shapes.parse(settings.SHAPES_PATH, format="turtle")
    return shapes


@lru_cache
def get_validation_report() -> ValidationReport:
    return run_validation(get_knowledge_graph().graph, load_shapes())
