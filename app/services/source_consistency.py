"""Reproducible, offline consistency report: python -m app.services.source_consistency."""
import argparse
import json
from pathlib import Path

from app.services.graph_store import GraphStore


def report(graph_path: Path, source_path: Path | None = None) -> dict:
    store = GraphStore(graph_path, load_sources=False)
    concepts = graph_path.with_name('pdp_concepts.ttl')
    if concepts.exists():
        store.graph.parse(concepts, format='turtle')
    issues = store.validate_consistency()
    missing = []
    if source_path:
        source = GraphStore(source_path)
        missing = sorted(set(source.provisions) - set(store.provisions), key=source.sort_key)
    return {
        'graph': str(graph_path), 'provision_count': len(store.provisions),
        'dangling_references': issues, 'missing_source_provisions': missing,
        'legal_verification': 'not_performed',
        'scope': 'Original UU 27/2022; not consolidated current law. Pasal 53 is affected by MK 151/PUU-XXII/2024.',
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph', type=Path, default=Path('data/pdp_graph.ttl'))
    parser.add_argument('--source', type=Path)
    args = parser.parse_args()
    result = report(args.graph, args.source)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result['dangling_references'] or result['missing_source_provisions'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
