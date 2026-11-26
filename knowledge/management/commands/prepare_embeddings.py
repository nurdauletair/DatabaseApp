from django.conf import settings
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help="Download only one pinned safetensors embedding model; no GPT requests."
    def handle(self,*args,**opts):
        from huggingface_hub import snapshot_download
        files=["model.safetensors","config.json","modules.json","sentence_bert_config.json",
               "tokenizer.json","tokenizer_config.json","special_tokens_map.json","sentencepiece.bpe.model","1_Pooling/config.json"]
        snapshot_download(repo_id=settings.EMBEDDING_MODEL,revision=settings.EMBEDDING_REVISION,
            local_dir=str(settings.EMBEDDING_PATH),allow_patterns=files,max_workers=2)
        from knowledge.embeddings import embed
        vector=embed("Емхана қызметтері","query")
        self.stdout.write(self.style.SUCCESS(f"Local model ready: {len(vector)} dimensions; {sum(p.stat().st_size for p in settings.EMBEDDING_PATH.rglob('*') if p.is_file())/1e6:.1f} MB"))
