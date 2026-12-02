"""Satu instance graf yang dipakai bersama oleh semua fitur (Ask, Search)."""

from functools import lru_cache

from app.core.config import settings
from app.services.graph_store import GraphStore


@lru_cache
def get_store() -> GraphStore:
    return GraphStore(settings.GRAPH_PATH)
