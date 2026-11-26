import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from knowledge.rag import answer,retrieve_chunks
from knowledge.llm import ask_llm
from knowledge.evaluation import metadata,save_evidence

class Command(BaseCommand):
    help="Five fixed RAG cases. Actual paid generation requires explicit --run-llm (at most five calls)."
    def add_arguments(self,parser):
        parser.add_argument('--run-llm',action='store_true')
        parser.add_argument('--output',default='evidence/lab13/rag-evaluation.json')
    def handle(self,*args,**opts):
        cases=json.loads((settings.BASE_DIR/'knowledge/data/rag-eval.json').read_text())
        if len(cases)!=5: raise CommandError('Expected five fixed questions')
        path=Path(opts['output'])
        result={**metadata(),'threshold':settings.RAG_MAX_DIST,'llm_evaluated':opts['run_llm'],'complete':False,'api_calls':0,'cases':[]}
        with patch('knowledge.rag.ask_llm',wraps=ask_llm) as counted:
            for case in cases:
                start=perf_counter();entry=dict(case)
                nearest=retrieve_chunks(case['question'],3)
                entry['nearest']=[{'article':c.article.slug,'distance':float(c.dist)} for c in nearest]
                if opts['run_llm']:
                    try:
                        entry['result']=answer(case['question'])
                        entry['expected_source_found']=bool(case['expected_article'] and any(c.article.slug==case['expected_article'] and c.dist<=settings.RAG_MAX_DIST for c in nearest))
                        entry['refusal_matches']=entry['result']['refused']==case['must_refuse']
                    except Exception as error:
                        entry['error']=type(error).__name__
                entry['ms']=(perf_counter()-start)*1000
                result['cases'].append(entry);result['api_calls']=counted.call_count
                save_evidence(path,result)
        result['complete']=all('result' in c for c in result['cases']) if opts['run_llm'] else True
        save_evidence(path,result)
        self.stdout.write(f"{len(cases)} cases; {result['api_calls']} GPT calls; complete={result['complete']}")
