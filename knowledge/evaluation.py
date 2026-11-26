from hashlib import sha256
import json
from django.conf import settings
from django.utils import timezone
from .models import Service,Article

def recall_at_k(found,relevant,k=5):
    relevant=set(relevant)
    return len(set(found[:k])&relevant)/len(relevant) if relevant else 0.0

def reciprocal_rank(found,relevant):
    relevant=set(relevant)
    return next((1/i for i,item in enumerate(found,1) if item in relevant),0.0)

def metadata():
    payload={"services":list(Service.objects.order_by("slug").values("slug","name","category","description","price","active")),
             "articles":list(Article.objects.order_by("slug").values("slug","title","text","published"))}
    digest=sha256(json.dumps(payload,ensure_ascii=False,default=str,sort_keys=True).encode()).hexdigest()
    return {"created_at":timezone.localtime().isoformat(),"model":settings.EMBEDDING_MODEL,
            "revision":settings.EMBEDDING_REVISION,"dimensions":384,"chunker_version":"paragraph-sentence-v1","chunk_max_chars":settings.CHUNK_MAX_CHARS,
            "corpus_sha256":digest}

def save_evidence(path,result):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+".tmp")
    temporary.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+"\n")
    temporary.replace(path)
