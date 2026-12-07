"""Load optional cached external context, without network requests."""
import logging
from pathlib import Path

from rdflib import Graph

logger = logging.getLogger(__name__)


def load_enrichment(path: Path | None) -> Graph:
    if path is None or not path.is_file():
        return Graph()
    try:
        # Parse separately so a syntax error never leaves a partial snapshot.
        return Graph().parse(path, format="turtle")
    except Exception:
        logger.warning("Ignoring unreadable enrichment snapshot: %s", path)
        return Graph()
