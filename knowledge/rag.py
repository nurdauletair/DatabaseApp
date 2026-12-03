"""Retrieve public clinic policies, then ask GPT to answer from those sources only."""
import re

from django.conf import settings
from django.urls import reverse
from pgvector.django import CosineDistance

from .embeddings import query_vector
from .llm import SYSTEM, ask_llm
from .response_cache import answer_key, read_answer, write_answer
from .models import Chunk

UNKNOWN = "Білмеймін: анықтамалықта бұл туралы ақпарат жоқ."


def retrieve_chunks(question, k=3):
    return list(
        Chunk.objects.filter(article__published=True)
        .exclude(embedding=None)
        .select_related("article")
        .defer("embedding")
        .annotate(dist=CosineDistance("embedding", query_vector(question)))
        .order_by("dist")[:k]
    )


def answer(question, k=3, *, use_cache=True, cache_prefix=""):
    question = " ".join(question.split())
    chunks = [
        chunk for chunk in retrieve_chunks(question, k)
        if chunk.dist <= settings.RAG_MAX_DIST
    ]
    usage = {"input_tokens": 0, "output_tokens": 0}
    if not chunks:
        return {
            "answer": UNKNOWN, "grounded": True, "sources": [],
            "usage": usage, "llm_called": False, "refused": True, "cache_hit": False,
        }

    context = [
        {"source": number, "title": chunk.article.title, "text": chunk.text}
        for number, chunk in enumerate(chunks, start=1)
    ]
    key = answer_key(question, [
        {**item, "article_id": chunk.article_id, "slug": chunk.article.slug,
         "distance": round(float(chunk.dist), 6)}
        for item, chunk in zip(context, chunks)
    ], SYSTEM)
    if cache_prefix:
        key += ":" + cache_prefix
    if use_cache:
        cached = read_answer(key)
        if cached is not None:
            return {**cached, "cache_hit": True, "llm_called": False, "usage": {"input_tokens": 0, "output_tokens": 0}}
    text, usage = ask_llm(question, context)
    cited = {int(number) for number in re.findall(r"\[(\d+)\]", text)}
    refused = text.startswith("Білмеймін")
    valid_numbers = set(range(1, len(chunks) + 1))
    # This checks citation structure, not the factual truth of every sentence.
    grounded = (refused and not cited) or (bool(cited) and cited <= valid_numbers)
    sources = [
        {
            "number": number,
            "article_id": chunk.article_id,
            "title": chunk.article.title,
            "text": chunk.text,
            "url": reverse("knowledge:article", args=[chunk.article.slug]),
            "distance": round(float(chunk.dist), 6),
            "cited": number in cited,
        }
        for number, chunk in enumerate(chunks, start=1)
    ]
    result = {
        "answer": text, "grounded": grounded, "sources": sources,
        "usage": usage, "llm_called": True, "refused": refused, "cache_hit": False,
    }
    if use_cache and grounded and not refused:
        write_answer(key, result)
    return result
