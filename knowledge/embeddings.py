"""One pinned local CPU model. Web requests never download models."""
from functools import lru_cache
from threading import Lock
from django.conf import settings
from .text import clean_text

class KnowledgeError(Exception): pass
_lock=Lock()

@lru_cache(maxsize=1)
def get_model():
    path=settings.EMBEDDING_PATH
    if not (path/"model.safetensors").exists():
        raise KnowledgeError("Іздеу моделі дайын емес. Әкімшіге хабарласыңыз.")
    import torch
    from sentence_transformers import SentenceTransformer
    torch.set_num_threads(2)
    return SentenceTransformer(str(path),device="cpu",local_files_only=True,trust_remote_code=False)

def embed(texts,kind="passage"):
    if kind not in {"query","passage"}: raise ValueError("Unknown embedding kind")
    single=isinstance(texts,str)
    values=[texts] if single else list(texts)
    if not values: return []
    with _lock:
        vectors=get_model().encode([f"{kind}: {clean_text(t)}" for t in values],normalize_embeddings=True,batch_size=16,show_progress_bar=False)
    result=vectors.tolist()
    return result[0] if single else result

@lru_cache(maxsize=128)
def _query(text): return tuple(embed(text,"query"))

def query_vector(text): return list(_query(clean_text(text)))
