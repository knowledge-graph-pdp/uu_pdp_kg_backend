"""Concurrent first-use SPARQL parsing must not corrupt pyparsing's parse actions.

pyparsing discovers each parse action's arity on its first call; two threads doing that at once
leave a wrong arity cached and every later parse fails with
``TypeError: <lambda>() missing 1 required positional argument``. The state is process-global,
so each trial runs in a fresh interpreter.
"""
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

SCRIPT = r"""
import threading
from app.services.sparql import prepare

Q = ('PREFIX p: <urn:p#> SELECT DISTINCT ?s WHERE { VALUES ?t { p:A p:B } ?s a ?t ; p:r ?x . '
     'FILTER(CONTAINS(LCASE(STR(?x)), "data")) } ORDER BY ?s LIMIT 5')
N = 8
errors = []
barrier = threading.Barrier(N)

def run():
    barrier.wait()
    try:
        prepare(Q)
    except Exception as error:
        errors.append(repr(error))

threads = [threading.Thread(target=run) for _ in range(N)]
for t in threads:
    t.start()
for t in threads:
    t.join()
prepare(Q)
assert not errors, errors
print("ok")
"""


def test_concurrent_first_parse_is_safe():
    for _ in range(4):
        result = subprocess.run(
            [sys.executable, "-c", SCRIPT], cwd=BACKEND, capture_output=True, text=True, timeout=60
        )
        assert result.returncode == 0, result.stderr[-800:]
        assert result.stdout.strip() == "ok"
