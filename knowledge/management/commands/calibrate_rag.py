import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from knowledge.rag import retrieve_chunks
from knowledge.evaluation import metadata,save_evidence

class Command(BaseCommand):
    help="Choose a distance cutoff using a separate predeclared 8 positive/8 unknown set. No GPT calls."
    def add_arguments(self,parser): parser.add_argument('--output',default='evidence/lab13/rag-calibration.json')
    def handle(self,*args,**opts):
        cases=json.loads((settings.BASE_DIR/'knowledge/data/calibration.json').read_text())
        for case in cases:
            nearest=retrieve_chunks(case['question'],3)
            case['nearest_distance']=float(nearest[0].dist) if nearest else 2.0
            case['nearest_articles']=[c.article.slug for c in nearest]
        values=sorted(set(c['nearest_distance'] for c in cases))
        thresholds=[0.0]+[(a+b)/2 for a,b in zip(values,values[1:])]+[min(2.0,values[-1]+.000001)]
        trials=[]
        for threshold in thresholds:
            fp=sum(not c['known'] and c['nearest_distance']<=threshold for c in cases)
            fn=sum(c['known'] and c['nearest_distance']>threshold for c in cases)
            trials.append({'threshold':threshold,'false_positive':fp,'false_negative':fn,'loss':3*fp+fn})
        chosen=min(trials,key=lambda t:(t['loss'],t['false_positive'],t['threshold']))
        result={**metadata(),'api_calls':0,'rule':'Minimize 3*false_positive + false_negative; ties choose fewer false positives, then smaller threshold.',
            'note':'Tiny development calibration, not a guarantee of answerability. Five RAG evaluation questions are separate.',
            'selected':chosen,'cases':cases,'trials':trials}
        save_evidence(Path(opts['output']),result)
        self.stdout.write(json.dumps(chosen))
