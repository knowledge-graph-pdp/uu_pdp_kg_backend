#!/usr/bin/env python3
"""Rebuild curated RDF offline; --fetch explicitly refreshes public Wikidata JSON."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import re
import os
from tempfile import TemporaryDirectory
from rdflib import Graph, Namespace, Literal, RDF, RDFS, URIRef
from rdflib.namespace import SKOS, DCTERMS, XSD

ROOT = Path(__file__).resolve().parents[1]
D = Namespace('https://pdp-graph.example.org/data/')
PDP = Namespace('https://pdp-graph.example.org/ontology#')
WD = Namespace('http://www.wikidata.org/entity/')


def validate_qid(qid):
    if not isinstance(qid, str) or not re.fullmatch(r"Q[1-9][0-9]*", qid):
        raise ValueError("Invalid Wikidata entity ID")
    return qid


def load_snapshots(directory, mappings):
    entities = {}
    for row in mappings:
        qid = validate_qid(row['entity_id'])
        entity = json.loads((directory / (qid + '.json')).read_text())['entities'][qid]
        if entity.get('id') != qid or not entity.get('lastrevid') or entity.get('missing') is not None:
            raise ValueError('Invalid snapshot: ' + qid)
        entities[qid] = entity
    return entities


def build_graph(mappings, entities, retrieved_at):
    g = Graph()
    for name, namespace in [('d', D), ('pdp', PDP), ('skos', SKOS), ('wd', WD), ('dcterms', DCTERMS), ('rdfs', RDFS)]:
        g.bind(name, namespace)
    for row in mappings:
        if row['relation'] not in ('closeMatch', 'relatedMatch'):
            raise ValueError('Unsupported mapping relation')
        validate_qid(row['entity_id'])
        entity = entities[row['entity_id']]
        local, external = D['Concept_' + row['concept']], WD[row['entity_id']]
        relation = SKOS[row['relation']]
        record = D['Mapping_' + row['concept']]
        source = URIRef('https://www.wikidata.org/wiki/Special:EntityData/' + row['entity_id'] + '.json')
        g.add((local, relation, external))
        for predicate, value in [(RDF.type, PDP.ExternalMapping), (RDF.subject, local), (RDF.predicate, relation), (RDF.object, external),
                                 (PDP.mappingReason, Literal(row['mapping_reason'])), (PDP.sourceRevision, Literal(entity['lastrevid'], datatype=XSD.integer)),
                                 (DCTERMS.source, source), (DCTERMS.modified, Literal(retrieved_at, datatype=XSD.dateTime))]:
            g.add((record, predicate, value))
        g.add((external, DCTERMS.modified, Literal(entity['modified'], datatype=XSD.dateTime)))
        for field, predicate in [('labels', RDFS.label), ('descriptions', DCTERMS.description), ('aliases', SKOS.altLabel)]:
            for language in ('id', 'en'):
                values = entity.get(field, {}).get(language, [])
                if isinstance(values, dict):
                    values = [values]
                for value in values:
                    g.add((external, predicate, Literal(value['value'], lang=language)))
    return g


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true', help='Refresh full raw JSON and retrieval timestamp (requires network).')
    args = parser.parse_args()
    path = ROOT / 'data/wikidata/manifest.json'
    manifest = json.loads(path.read_text())
    directory = path.parent / 'raw'
    # Check every identifier before any path construction or network request.
    for row in manifest['mappings']:
        validate_qid(row['entity_id'])
    if args.fetch:
        # Fetch and validate the complete candidate generation before publication.
        with TemporaryDirectory(prefix='wikidata-', dir=path.parent) as temporary:
            stage = Path(temporary)
            for row in manifest['mappings']:
                qid = validate_qid(row['entity_id'])
                result = subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location', '--max-time', '60',
                                         'https://www.wikidata.org/wiki/Special:EntityData/' + qid + '.json'], check=True, capture_output=True)
                (stage / (qid + '.json')).write_bytes(result.stdout)
            entities = load_snapshots(stage, manifest['mappings'])
            manifest['retrieved_at'] = datetime.now(timezone.utc).isoformat()
            graph = build_graph(manifest['mappings'], entities, manifest['retrieved_at'])
            staged_rdf = stage / 'pdp_enrichment.ttl'
            graph.serialize(staged_rdf, format='turtle')
            staged_manifest = stage / 'manifest.json'
            staged_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
            directory.mkdir(parents=True, exist_ok=True)
            publications = [(stage / (row['entity_id'] + '.json'), directory / (row['entity_id'] + '.json'))
                            for row in manifest['mappings']]
            publications += [(staged_rdf, ROOT / 'data/pdp_enrichment.ttl'), (staged_manifest, path)]
            # Manifest is the commit marker; roll back ordinary publication failures.
            originals = {target: target.read_bytes() if target.exists() else None for _, target in publications}
            published = []
            try:
                for source, target in publications:
                    os.replace(source, target)
                    published.append(target)
            except OSError:
                for target in reversed(published):
                    original = originals[target]
                    if original is None:
                        target.unlink(missing_ok=True)
                    else:
                        target.write_bytes(original)
                raise
    else:
        entities = load_snapshots(directory, manifest['mappings'])
        graph = build_graph(manifest['mappings'], entities, manifest['retrieved_at'])
        graph.serialize(ROOT / 'data/pdp_enrichment.ttl', format='turtle')
    print(f'Wrote {len(graph)} triples for {len(entities)} mappings')


if __name__ == '__main__':
    main()
