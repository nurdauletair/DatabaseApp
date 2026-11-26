"""Shared persistent limits and audit for the HTML form and REST endpoint."""
from datetime import timedelta
from time import perf_counter

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .embeddings import KnowledgeError
from .models import AskLog
from .rag import answer


class AskLimit(KnowledgeError):
    pass


def reserve_request(user, question):
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        now = timezone.now()
        logs = AskLog.objects.filter(user=user)
        minute_count = logs.filter(created_at__gte=now - timedelta(minutes=1)).count()
        day_count = logs.filter(created_at__gte=now - timedelta(days=1)).count()
        if minute_count >= 10 or day_count >= settings.RAG_REQUESTS_PER_DAY:
            raise AskLimit("Сұраныс лимиті аяқталды. Кейінірек қайталаңыз.")
        return AskLog.objects.create(user=user, question=question, model=settings.OPENAI_MODEL)


def ask_for_user(user, question):
    log = reserve_request(user, question)
    start = perf_counter()
    try:
        result = answer(question)
        log.answer = result["answer"]
        log.grounded = result["grounded"]
        log.sources = result["sources"]
        if result["refused"]:
            log.status = "refused"
        else:
            log.status = "success" if result["grounded"] else "unverified"
        log.input_tokens = result["usage"]["input_tokens"]
        log.output_tokens = result["usage"]["output_tokens"]
        return result
    except KnowledgeError:
        log.status = "error"
        raise
    except Exception:
        log.status = "error"
        raise KnowledgeError("Көмекші уақытша қолжетімсіз. Әкімшіге хабарласыңыз.") from None
    finally:
        log.duration_ms = round((perf_counter() - start) * 1000)
        log.save(update_fields=[
            "answer", "grounded", "sources", "status", "input_tokens",
            "output_tokens", "duration_ms",
        ])
