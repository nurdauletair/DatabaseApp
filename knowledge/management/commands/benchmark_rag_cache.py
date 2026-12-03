"""Measure five known questions and their repeats with and without Redis."""
import json
from pathlib import Path
from statistics import mean
from time import perf_counter
from uuid import uuid4

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from knowledge.embeddings import get_model
from knowledge.rag import answer, retrieve_chunks
from knowledge.response_cache import redis_client

QUESTIONS = [
    "Қабылдауға өзіммен бірге қандай құжат алуым керек?",
    "Қабылдаудан неше сағат бұрын бас тартуға болады?",
    "Жұмыс күндері емхана нешеде ашылып, нешеде жабылады?",
    "Дәрігер қабылдауына қалай жазыламын?",
    "Балаға қандай құжаттар алып келеміз?",
]


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--run-llm", action="store_true")
        parser.add_argument("--output", default=".local-backups/lab14-cache.json")

    def handle(self, *args, **options):
        if not options["run_llm"] or not settings.CLINIC_CLOUD:
            raise CommandError("Enable CLINIC_CLOUD and pass --run-llm for a real benchmark.")
        redis_client(settings.RAG_REDIS_URL).ping()
        get_model()
        for question in QUESTIONS:
            if not any(chunk.dist <= settings.RAG_MAX_DIST for chunk in retrieve_chunks(question)):
                raise CommandError("A benchmark question has no eligible context.")
        output = Path(options["output"])
        output.parent.mkdir(parents=True, exist_ok=True)
        runs = {}
        prefix = uuid4().hex
        for cached in (False, True):
            rows = []
            for question in QUESTIONS * 2:
                start = perf_counter()
                result = answer(question, use_cache=cached, cache_prefix=prefix)
                rows.append({
                    "question": question, "ms": (perf_counter() - start) * 1000,
                    "cache_hit": result["cache_hit"], "llm_called": result["llm_called"],
                    **result["usage"],
                })
            summary = {
                "mean_ms": mean(row["ms"] for row in rows),
                **{key: sum(row[key] for row in rows) for key in
                   ("cache_hit", "llm_called", "input_tokens", "output_tokens")},
            }
            runs["with_cache" if cached else "without_cache"] = {"summary": summary, "rows": rows}
            output.write_text(json.dumps(runs, ensure_ascii=False, indent=2) + "\n")
            self.stdout.write(str(summary))
