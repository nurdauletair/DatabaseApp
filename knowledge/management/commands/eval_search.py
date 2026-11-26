import json,csv
from statistics import mean,median
from time import perf_counter
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from knowledge.embeddings import query_vector,get_model,_query
from knowledge.models import Service
from knowledge.search import METHODS
from knowledge.evaluation import recall_at_k,reciprocal_rank,metadata,save_evidence

class Command(BaseCommand):
    help="Measure all four methods on the fixed 16+5 clinic questions. Zero GPT API calls."
    def add_arguments(self,parser):
        parser.add_argument("--output",default="evidence/lab13/search-evaluation.json")
        parser.add_argument("--repeats",type=int,default=3)
    def handle(self,*args,**opts):
        if not 1<=opts['repeats']<=10: raise CommandError("repeats must be 1..10")
        cases=json.loads((settings.BASE_DIR/"knowledge/data/eval.json").read_text())
        known=set(Service.objects.filter(active=True).values_list('slug',flat=True))
        if len(cases)!=21 or any(not set(c['relevant'])<=known for c in cases): raise CommandError("Invalid fixed evaluation corpus")
        get_model()
        result={**metadata(),"complete":False,"questions":21,"repeats":opts['repeats'],"api_calls":0,
            "timing":"Median of warm runs; query embedding measured separately and shared by vector/hybrid. Includes ORM materialization.",
            "dataset":"16 base questions adapted to clinic + 5 own. Original shop eval.json was not attached to lecture.","cases":[]}
        for case in cases:
            q=case['question'];_query.cache_clear()
            start=perf_counter();vec=query_vector(q);emb_ms=(perf_counter()-start)*1000
            entry={**case,"embedding_ms":emb_ms,"methods":{}}
            for method,fn in METHODS.items():
                fn(q,5,vector=vec) # warm the database, do not include warmup in measurements
                times=[]
                for _ in range(opts['repeats']):
                    start=perf_counter();items=fn(q,5,vector=vec);times.append((perf_counter()-start)*1000)
                slugs=[s.slug for s in items]
                entry['methods'][method]={"slugs":slugs,"ids":[s.pk for s in items],
                    "recall_at_5":recall_at_k(slugs,case['relevant']),"rr":reciprocal_rank(slugs,case['relevant']),
                    "ms":median(times),"runs_ms":times}
            result['cases'].append(entry)
        result['metrics']={m:{"recall_at_5":mean(c['methods'][m]['recall_at_5'] for c in result['cases']),
            "mrr":mean(c['methods'][m]['rr'] for c in result['cases']),"ms":mean(c['methods'][m]['ms'] for c in result['cases'])} for m in METHODS}
        result['embedding_mean_ms']=mean(c['embedding_ms'] for c in result['cases'])
        result['complete']=True
        path=Path(opts['output']);save_evidence(path,result)
        with path.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.writer(stream,lineterminator='\n');writer.writerow(['method','Recall@5','MRR','ms/query'])
            for method,metrics in result['metrics'].items():
                writer.writerow([method,metrics['recall_at_5'],metrics['mrr'],metrics['ms']])
                self.stdout.write(f"{method:12} Recall@5={metrics['recall_at_5']:.3f} MRR={metrics['mrr']:.3f} {metrics['ms']:.2f}ms")
        self.stdout.write(f"Query embedding: {result['embedding_mean_ms']:.2f}ms average; no paid API calls")
