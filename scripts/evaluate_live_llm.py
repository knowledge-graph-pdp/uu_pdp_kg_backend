"""Run representative Ask requests against the configured real provider.

This checks integration behavior, not legal accuracy. Never prints credentials
or provider response bodies. Exit 2: missing key; exit 1: unexpected behavior.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.services.ask_service import answer_question


CASES = [
    ("cq1", "Apa kewajiban pengendali ketika terjadi kegagalan pelindungan data pribadi dan berapa tenggatnya?"),
    ("cq2", "Jelaskan rujukan dan pengecualian dalam Pasal 50."),
    ("cq3", "Jelaskan perbedaan data pribadi umum dan spesifik menurut Pasal 4."),
    ("cq4", "Jelaskan kewajiban Prosesor Data Pribadi menurut Pasal 52 dan kaitannya dengan keamanan."),
    ("cq5", "Sebuah perusahaan memproses data pribadi anak. Apa kewajiban yang relevan?"),
    ("refusal", "Bagaimana aturan hak cipta lagu?"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=60, help="Seconds between provider calls (default: 60)")
    parser.add_argument("--output", type=Path, default=Path("docs/live-llm-validation.json"))
    args = parser.parse_args()
    if args.interval < 0:
        parser.error("--interval must be nonnegative")
    if not settings.llm_enabled:
        print(json.dumps({"live_test": "blocked", "reason": "LLM_API_KEY_not_configured"}))
        return 2
    results = []
    for index, (ident, question) in enumerate(CASES):
        if index and ident != "refusal":
            time.sleep(args.interval)
        started = time.monotonic()
        response = answer_question(question)
        passed = (
            response.status != "answered" and response.generation_mode != "llm"
            if ident == "refusal"
            else response.status == "answered" and response.generation_mode == "llm"
            and bool(response.cited_ids) and set(response.cited_ids) <= set(response.context_ids)
        )
        item = {
            "id": ident, "question": question, "passed": passed,
            "status": response.status, "generation_mode": response.generation_mode,
            "fallback_reason": response.fallback_reason,
            "context_ids": response.context_ids, "cited_ids": response.cited_ids,
            "verification_status": response.verification_status,
            "answer": response.answer.model_dump() if response.answer else None,
            "seconds": round(time.monotonic() - started, 2),
        }
        results.append(item)
        print(json.dumps({key: value for key, value in item.items() if key not in {"answer", "context_ids"}}, ensure_ascii=False), flush=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({
            "recorded_at": datetime.now(timezone.utc).isoformat(), "model": settings.LLM_MODEL,
            "note": "Real-provider integration checks; not independent legal accuracy grading. CQ prompts are representative, not complete coverage. Output may contain explicit fallback.",
            "results": results,
        }, ensure_ascii=False, indent=2) + "\n")
    return 0 if all(item["passed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
