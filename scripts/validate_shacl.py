"""Validasi graf UU PDP terhadap data/shapes.ttl.

Pemakaian: python scripts/validate_shacl.py
Keluar dengan kode 1 bila ada pelanggaran, sehingga bisa dipakai di CI.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.shacl import load_shapes, run_validation  # noqa: E402
from app.services.store import get_knowledge_graph  # noqa: E402


def main() -> int:
    graph = get_knowledge_graph().graph
    report = run_validation(graph, load_shapes())
    print(f"Triple: {len(graph)}  ·  Node shape: {report.shapes}  ·  Conforms: {report.conforms}")
    for violation in report.violations:
        print(f"- [{violation.shape}] {violation.focus} {violation.path or ''} {violation.value or ''}: {violation.message}")
    return 0 if report.conforms else 1


if __name__ == "__main__":
    raise SystemExit(main())
