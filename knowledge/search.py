"""Four comparable searches over public clinic services."""
import re
from functools import reduce
from operator import or_
from time import perf_counter

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import Q
from pgvector.django import CosineDistance

from .embeddings import query_vector
from .models import Service

LABELS = {
    "icontains": "Сөз бойынша",
    "fulltext": "Толық мәтін",
    "vector": "Мағына бойынша",
    "hybrid": "Біріктірілген",
}


def _base():
    return Service.objects.filter(active=True).defer("embedding")


def words(question):
    tokens = re.findall(r"[^\W_]+", question, flags=re.UNICODE)
    return [word for word in tokens if len(word) > 2][:40]


def keyword_search(question, k=5, **kwargs):
    tokens = words(question)
    if not tokens:
        return []
    condition = reduce(or_, (
        Q(name__icontains=word)
        | Q(description__icontains=word)
        | Q(category__icontains=word)
        for word in tokens
    ))
    return list(_base().filter(condition).order_by("id")[:k])


def fulltext_search(question, k=5, **kwargs):
    tokens = words(question)
    if not tokens:
        return []
    vector = SearchVector("name", "description", "category", config="simple")
    query = SearchQuery(" OR ".join(tokens), search_type="websearch", config="simple")
    return list(
        _base().annotate(rank=SearchRank(vector, query))
        .filter(rank__gt=0).order_by("-rank", "id")[:k]
    )


def vector_search(question, k=5, vector=None):
    if vector is None:
        vector = query_vector(question)
    return list(
        _base().exclude(embedding=None)
        .annotate(dist=CosineDistance("embedding", vector))
        .order_by("dist")[:k]
    )


def hybrid_search(question, k=5, vector=None, c=60):
    scores, objects = {}, {}
    rankings = (fulltext_search(question, 20), vector_search(question, 20, vector))
    for results in rankings:
        for rank, item in enumerate(results, start=1):
            scores[item.pk] = scores.get(item.pk, 0) + 1 / (c + rank)
            # Keep cosine distance when a service occurs in both lists.
            if item.pk not in objects or hasattr(item, "dist"):
                objects[item.pk] = item
    result = []
    for pk in sorted(scores, key=lambda pk: (-scores[pk], pk))[:k]:
        item = objects[pk]
        item.rrf = scores[pk]
        result.append(item)
    return result


METHODS = {
    "icontains": keyword_search,
    "fulltext": fulltext_search,
    "vector": vector_search,
    "hybrid": hybrid_search,
}


def compare_search(question, k=5):
    start = perf_counter()
    vector = query_vector(question)
    embedding_ms = (perf_counter() - start) * 1000
    columns = []
    for method, function in METHODS.items():
        start = perf_counter()
        items = function(question, k, vector=vector)
        columns.append({
            "method": method, "label": LABELS[method], "items": items,
            "ms": (perf_counter() - start) * 1000,
        })
    return columns, embedding_ms
