import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from knowledge.models import Service,Article

class Command(BaseCommand):
    help="Add synthetic public clinic services and policies once; never overwrite existing records."
    @transaction.atomic
    def handle(self,*args,**opts):
        data=json.loads((settings.BASE_DIR/"knowledge/data/catalog.json").read_text())
        services=articles=0
        for row in data["services"]:
            obj,created=Service.objects.get_or_create(slug=row["slug"],defaults={k:v for k,v in row.items() if k!="slug"})
            services+=created
        for row in data["articles"]:
            obj,created=Article.objects.get_or_create(slug=row["slug"],defaults={k:v for k,v in row.items() if k!="slug"})
            articles+=created
        self.stdout.write(self.style.SUCCESS(f"Added {services} services, {articles} articles. Existing clinic records unchanged."))
