"""Isolated, local-only SPARQL evaluation."""
from itertools import islice
import pickle
from rdflib import Graph, URIRef, BNode, Literal, RDFS, SKOS
from rdflib.plugins.sparql import prepareQuery, prepareUpdate
from rdflib.plugins.sparql.parserutils import CompValue
from pyparsing import ParseResults


def walk(value):
    if isinstance(value, CompValue):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, (list, tuple, ParseResults)):
        for child in value:
            yield from walk(child)


def evaluate(query, graph_path, concepts_path, enrichment_path=None):
    try:
        prepared = prepareQuery(query)
    except Exception:
        # Update requests (INSERT/DELETE/LOAD/...) are not valid query grammar; name the real reason.
        try:
            prepareUpdate(query)
        except Exception:
            return {'error': 'invalid_query', 'message': 'Sintaks SPARQL tidak valid.'}
        return {'error': 'invalid_query', 'message': 'Hanya SELECT dan ASK yang diizinkan.'}
    if prepared.algebra.name not in {'SelectQuery', 'AskQuery'}:
        return {'error': 'invalid_query', 'message': 'Hanya SELECT dan ASK yang diizinkan.'}
    for node in walk(prepared.algebra):
        if node.name in {'ServiceGraphPattern', 'DatasetClause'} or node.get('datasetClause') and 'datasetClause' in node:
            return {'error': 'invalid_query', 'message': 'SERVICE dan FROM tidak diizinkan; gunakan dataset lokal.'}
    from app.services.graph_store import load_source_overlay
    graph = Graph().parse(graph_path, format='turtle')
    load_source_overlay(graph, graph_path)
    graph.parse(concepts_path, format='turtle')
    from app.services.enrichment import load_enrichment
    graph += load_enrichment(enrichment_path)
    from app.services.explore_service import ExploreService
    explorer = ExploreService(graph_path, concepts_path, enrichment_path)

    def binding(value):
        if value is None:
            return None
        uri = isinstance(value, URIRef)
        entity = explorer.by_iri.get(str(value)) if uri else None
        return {'type': 'uri' if uri else 'bnode' if isinstance(value, BNode) else 'literal',
                'value': str(value), 'datatype': str(value.datatype) if isinstance(value, Literal) and value.datatype else None,
                'language': value.language if isinstance(value, Literal) else None,
                'label': entity.label if entity else None, 'explore_id': entity.id if entity else None}
    result = graph.query(prepared)
    if result.type == 'ASK':
        return {'query_type':'ASK', 'variables':[], 'rows':[], 'boolean':bool(result.askAnswer), 'returned_rows':None, 'truncated':False}
    variables = [str(v) for v in result.vars]
    rows = list(islice(result.bindings, 201))
    return {'query_type':'SELECT','variables':variables,
            'rows':[{v:binding(row.get(result.vars[i])) for i,v in enumerate(variables)} for row in rows[:200]],
            'boolean':None,'returned_rows':min(len(rows),200),'truncated':len(rows)>200}


def worker(send, query, graph_path, concepts_path, enrichment_path=None):
    try:
        result = evaluate(query, graph_path, concepts_path, enrichment_path)
        if len(pickle.dumps(result)) > 2_000_000:
            result = {'error':'result_too_large','message':'Hasil melebihi 2 MB. Kurangi kolom atau panjang nilai hasil.'}
        send.send(result)
    except Exception:
        send.send({'error':'execution_error','message':'Query gagal diproses. Periksa query atau ketersediaan dataset.'})
    finally:
        send.close()
