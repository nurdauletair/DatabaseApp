from time import perf_counter
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from knowledge.embeddings import embed
from knowledge.models import Service,Article,Chunk
from knowledge.text import fingerprint,split_text

class Command(BaseCommand):
    help="Index new or changed public services/articles; --all rebuilds their vectors only."
    def add_arguments(self,parser): parser.add_argument("--all",action="store_true")
    def handle(self,*args,**opts):
        start=perf_counter(); n_services=n_chunks=0
        # Compute outside a transaction, then verify the source under a row lock.
        pending=[s for s in Service.objects.filter(active=True).defer("embedding") if opts['all'] or s.embedding_hash!=fingerprint(s.text_for_embedding())]
        vectors=embed([s.text_for_embedding() for s in pending])
        with transaction.atomic():
            fresh={s.pk:s for s in Service.objects.select_for_update().filter(pk__in=[s.pk for s in pending]).defer("embedding")}
            updates=[]
            for old,vec in zip(pending,vectors):
                item=fresh.get(old.pk)
                if item and item.active and item.text_for_embedding()==old.text_for_embedding():
                    item.embedding=vec;item.embedding_hash=fingerprint(item.text_for_embedding());updates.append(item)
            Service.objects.bulk_update(updates,["embedding","embedding_hash"],batch_size=50)
            n_services=len(updates)
        for article in Article.objects.filter(published=True):
            if not opts['all'] and article.indexed_hash==article.content_hash() and article.chunks.exists(): continue
            pieces=split_text(article.text,settings.CHUNK_MAX_CHARS)
            vecs=embed([article.title+". "+piece for piece in pieces])
            with transaction.atomic():
                fresh=Article.objects.select_for_update().get(pk=article.pk)
                if fresh.content_hash()!=article.content_hash() or not fresh.published:
                    raise CommandError("Article changed during embedding; rerun embed_all.")
                fresh.chunks.all().delete()
                Chunk.objects.bulk_create([Chunk(article=fresh,position=i,text=text,embedding=vec) for i,(text,vec) in enumerate(zip(pieces,vecs))])
                Article.objects.filter(pk=fresh.pk).update(indexed_hash=fresh.content_hash())
                n_chunks+=len(pieces)
        self.stdout.write(self.style.SUCCESS(f"{n_services} services, {n_chunks} chunks, {perf_counter()-start:.1f} s; no LLM API calls"))
