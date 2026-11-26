from django.conf import settings
from django.db import models, transaction
from pgvector.django import VectorField, HnswIndex
from .text import clean_text, fingerprint

class Service(models.Model):
    slug=models.SlugField(unique=True)
    name=models.CharField("Қызмет атауы",max_length=160)
    category=models.CharField("Санаты",max_length=100)
    description=models.TextField("Сипаттамасы")
    price=models.DecimalField("Бағасы, ₸",max_digits=10,decimal_places=2)
    active=models.BooleanField("Қолжетімді",default=True)
    embedding=VectorField(dimensions=384,null=True,blank=True,editable=False)
    embedding_hash=models.CharField(max_length=64,blank=True,editable=False)
    class Meta:
        ordering=["id"]
        verbose_name="Қызмет"
        verbose_name_plural="Қызметтер"
        indexes=[HnswIndex(name="service_embedding_hnsw",fields=["embedding"],m=16,ef_construction=64,opclasses=["vector_cosine_ops"])]
    def __str__(self): return self.name
    def text_for_embedding(self):
        return clean_text(f"{self.name}. {self.category}. {self.description}")
    def save(self,*args,**kwargs):
        if self.embedding_hash and self.embedding_hash!=fingerprint(self.text_for_embedding()):
            self.embedding=None; self.embedding_hash=""
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"]=set(kwargs["update_fields"])|{"embedding","embedding_hash"}
        super().save(*args,**kwargs)

class Article(models.Model):
    slug=models.SlugField(unique=True)
    title=models.CharField("Тақырыбы",max_length=160)
    text=models.TextField("Мәтіні")
    published=models.BooleanField("Жарияланған",default=True)
    indexed_hash=models.CharField(max_length=64,blank=True,editable=False)
    class Meta:
        ordering=["id"]
        verbose_name="Анықтамалық мақаласы"
        verbose_name_plural="Анықтамалық мақалалары"
    def __str__(self): return self.title
    def content_hash(self):
        return fingerprint(f"chunker-v1:{settings.CHUNK_MAX_CHARS}\n{self.title}\n{self.text}")
    def save(self,*args,**kwargs):
        with transaction.atomic():
            old=type(self).objects.select_for_update().filter(pk=self.pk).first() if self.pk else None
            changed=old and (old.title,old.text,old.published)!=(self.title,self.text,self.published)
            if changed:
                self.indexed_hash=""
                if kwargs.get("update_fields") is not None:
                    kwargs["update_fields"]=set(kwargs["update_fields"])|{"indexed_hash"}
            super().save(*args,**kwargs)
            if changed: self.chunks.all().delete()

class Chunk(models.Model):
    article=models.ForeignKey(Article,on_delete=models.CASCADE,related_name="chunks")
    position=models.PositiveIntegerField()
    text=models.TextField()
    embedding=VectorField(dimensions=384,null=True,blank=True,editable=False)
    class Meta:
        ordering=["article_id","position"]
        constraints=[models.UniqueConstraint(fields=["article","position"],name="article_chunk_position_unique")]
        indexes=[HnswIndex(name="chunk_embedding_hnsw",fields=["embedding"],m=16,ef_construction=64,opclasses=["vector_cosine_ops"])]

class AskLog(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True)
    question=models.CharField("Сұрақ",max_length=500)
    answer=models.TextField("Жауап",blank=True)
    status=models.CharField(max_length=20,default="pending")
    grounded=models.BooleanField(default=False)
    sources=models.JSONField(default=list)
    input_tokens=models.PositiveIntegerField(default=0)
    output_tokens=models.PositiveIntegerField(default=0)
    duration_ms=models.PositiveIntegerField(default=0)
    model=models.CharField(max_length=100,blank=True)
    created_at=models.DateTimeField(auto_now_add=True,db_index=True)
    class Meta:
        ordering=["-created_at"]
        verbose_name="Көмекші сұранысы"
        verbose_name_plural="Көмекші сұраныстары"
