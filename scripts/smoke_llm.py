"""Small real-provider smoke test; exits nonzero for missing key or fallback.

Run from the backend root: .venv/bin/python scripts/smoke_llm.py
Uses existing backend settings; never prints credentials or provider response bodies.
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.services.ask_service import answer_question


def main() -> int:
    if not settings.llm_enabled:
        print(json.dumps({"live_test": "blocked", "reason": "LLM_API_KEY_not_configured"}))
        return 2
    response = answer_question("Jelaskan Pasal 46 ayat (1).")
    result = {
        "live_test": "passed" if response.generation_mode == "llm" and response.status == "answered" else "failed",
        "status": response.status,
        "generation_mode": response.generation_mode,
        "fallback_reason": response.fallback_reason,
        "context_ids": response.context_ids,
        "cited_ids": response.cited_ids,
        "verification_status": response.verification_status,
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["live_test"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
