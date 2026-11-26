import json
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TestCase,SimpleTestCase,Client,override_settings
from rest_framework.test import APIClient
from django.core.cache import cache
from knowledge.embeddings import KnowledgeError
from knowledge.evaluation import recall_at_k,reciprocal_rank
from knowledge.models import Service,Article,Chunk,AskLog
from knowledge.rag import answer,UNKNOWN
from knowledge.search import vector_search,hybrid_search,fulltext_search,keyword_search
from knowledge.service import ask_for_user,AskLimit
from knowledge.text import clean_text,split_text,fingerprint

def unit_vector(index=0):
    vec=[0.0]*384;vec[index]=1.0;return vec

def result(**changes):
    value={"answer":"Жеке куәлік керек [1].","grounded":True,"sources":[],
           "usage":{"input_tokens":20,"output_tokens":8},"llm_called":True,"refused":False}
    value.update(changes);return value

class TextAndMetricTests(SimpleTestCase):
    def test_html_cleanup_and_unicode(self):
        self.assertEqual(clean_text('<p>Қабылдау&nbsp; ережесі</p><script>BAD</script><p>  Екінші  жол </p>'),'Қабылдау ережесі\nЕкінші жол')

    def test_chunk_boundaries_and_no_lost_words(self):
        text=' '.join(['Қазақша сөйлем.']*70)
        chunks=split_text(text,200)
        self.assertTrue(all(0<len(c)<=200 for c in chunks))
        self.assertEqual(' '.join(chunks),clean_text(text))
        self.assertEqual(''.join(split_text('x'*501,200)),'x'*501)
        self.assertEqual(split_text('  '),[])
        first='A'*118
        second='B'*80
        third='C'*149
        paragraph_text='\n\n'.join([first,second,third])
        self.assertEqual([len(c) for c in split_text(paragraph_text,150)],[118,80,149])
        self.assertEqual([len(c) for c in split_text(paragraph_text,200)],[199,149])
        self.assertEqual([len(c) for c in split_text(paragraph_text,400)],[349])

    def test_known_metric_example_and_duplicates(self):
        self.assertEqual(recall_at_k(['B','A','D','C','E'],{'A','C'}),1)
        self.assertEqual(reciprocal_rank(['B','A','D','C','E'],{'A','C'}),.5)
        self.assertEqual(recall_at_k(['A','A'],{'A','C'}),.5)
        self.assertEqual(reciprocal_rank(['B'],{'A'}),0)

    def test_fixed_clinic_questions_and_disjoint_calibration(self):
        from pathlib import Path
        data=settings.BASE_DIR/'knowledge/data'
        cases=json.loads((data/'eval.json').read_text())
        self.assertEqual(len(cases),21)
        self.assertEqual([sum(c['group']==x for c in cases) for x in ('base16','own5')],[16,5])
        calibration=json.loads((data/'calibration.json').read_text())
        rag=json.loads((data/'rag-eval.json').read_text())
        self.assertFalse({c['question'] for c in calibration}&{c['question'] for c in rag})

class SearchDatabaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.near=Service.objects.create(slug='ecg',name='ЭКГ',category='Жүрек',description='Жүрек ырғағын тексеру',price=1000,embedding=unit_vector())
        cls.far=Service.objects.create(slug='skin',name='Тері',category='Кеңес',description='Тері кеңесі',price=2000,embedding=unit_vector(1))
        Service.objects.create(slug='hidden',name='Жасырын ЭКГ',category='Жүрек',description='Жүрек',price=1,active=False,embedding=unit_vector())

    @patch('knowledge.search.query_vector',return_value=unit_vector())
    def test_real_cosine_distance_excludes_inactive_and_unindexed(self,embed):
        Service.objects.create(slug='empty',name='Вектор жоқ',category='Жүрек',description='Жүрек',price=1)
        found=vector_search('мағына')
        self.assertEqual([x.slug for x in found],['ecg','skin'])
        self.assertAlmostEqual(found[0].dist,0)
        self.assertAlmostEqual(found[1].dist,1)
        self.assertIn('embedding',found[0].get_deferred_fields())

    def test_postgres_fulltext_and_keyword(self):
        self.assertEqual([x.slug for x in keyword_search('Жүрек')],['ecg'])
        self.assertEqual([x.slug for x in fulltext_search('ырғағын')],['ecg'])
        self.assertEqual(keyword_search('a'),[])

    def test_rrf_uses_rank_and_deduplicates(self):
        with patch('knowledge.search.fulltext_search',return_value=[self.far,self.near]),patch('knowledge.search.vector_search',return_value=[self.near]):
            items=hybrid_search('q')
        self.assertEqual([x.slug for x in items],['ecg','skin'])
        self.assertAlmostEqual(items[0].rrf,1/62+1/61)

    def test_service_edit_invalidates_vector(self):
        self.near.embedding_hash=fingerprint(self.near.text_for_embedding());self.near.save()
        self.near.description='Жаңартылған сипаттама';self.near.save(update_fields=['description'])
        self.near.refresh_from_db()
        self.assertIsNone(self.near.embedding)
        self.assertEqual(self.near.embedding_hash,'')

    def test_article_edit_or_unpublish_removes_old_chunks(self):
        article=Article.objects.create(slug='policy',title='Ереже',text='Ескі мәтін')
        Chunk.objects.create(article=article,position=0,text='Ескі мәтін',embedding=unit_vector())
        article.text='Жаңа мәтін';article.save()
        self.assertFalse(article.chunks.exists())

    def test_real_retrieval_only_published_articles(self):
        from knowledge.rag import retrieve_chunks
        a=Article.objects.create(slug='shown',title='Құжат',text='Жеке куәлік')
        b=Article.objects.create(slug='draft',title='Құпия',text='Жоба',published=False)
        for article in (a,b): Chunk.objects.create(article=article,position=0,text=article.text,embedding=unit_vector())
        with patch('knowledge.rag.query_vector',return_value=unit_vector()):
            found=retrieve_chunks('Құжат')
        self.assertEqual([x.article.slug for x in found],['shown'])

    @patch('knowledge.management.commands.embed_all.embed')
    def test_embed_all_is_incremental_and_force_rebuilds(self,embed):
        embed.side_effect=lambda texts:[unit_vector() for x in texts]
        Article.objects.create(slug='new',title='Тест',text='Жаңа мәтін')
        call_command('embed_all',stdout=StringIO())
        count=Chunk.objects.count();embed.reset_mock()
        call_command('embed_all',stdout=StringIO())
        self.assertEqual(Chunk.objects.count(),count)
        self.assertTrue(all(not call.args[0] for call in embed.call_args_list))
        call_command('embed_all',all=True,stdout=StringIO())
        self.assertEqual(Chunk.objects.count(),count)

class RAGTests(SimpleTestCase):
    def chunk(self,dist=.01):
        return SimpleNamespace(dist=dist,article_id=1,text='Жеке куәлік қажет.',article=SimpleNamespace(title='Құжаттар',slug='documents'))

    @patch('knowledge.rag.ask_llm')
    @patch('knowledge.rag.retrieve_chunks',return_value=[])
    def test_empty_retrieval_never_calls_gpt(self,retrieve,ask):
        out=answer('Белгісіз')
        self.assertEqual(out['answer'],UNKNOWN)
        self.assertFalse(out['llm_called']);ask.assert_not_called()

    @patch('knowledge.rag.ask_llm')
    def test_threshold_skips_distant_chunks_without_gpt(self,ask):
        with patch('knowledge.rag.retrieve_chunks',return_value=[self.chunk(1.0)]): out=answer('Алыс сұрақ')
        self.assertTrue(out['refused']);ask.assert_not_called()

    def test_valid_and_missing_or_invented_citations(self):
        for text,grounded in [('Жеке куәлік [1].',True),('Жеке куәлік.',False),('Жауап [9].',False),('Жауап [0].',False),('Білмеймін: ақпарат жоқ.',True)]:
            with self.subTest(text=text),patch('knowledge.rag.retrieve_chunks',return_value=[self.chunk()]),patch('knowledge.rag.ask_llm',return_value=(text,{'input_tokens':10,'output_tokens':5})):
                out=answer('Құжат?')
                self.assertEqual(out['grounded'],grounded)

    @override_settings(OPENAI_API_KEY='not-a-real-key')
    @patch('knowledge.llm.OpenAI')
    def test_gpt_uses_official_endpoint_no_tools_no_retries_no_storage(self,factory):
        from knowledge.llm import ask_llm
        factory.return_value.__enter__.return_value.responses.create.return_value=SimpleNamespace(status='completed',output_text='Жауап [1]',usage=SimpleNamespace(input_tokens=9,output_tokens=4))
        text,usage=ask_llm('Сұрақ',[{'source':1,'text':'Ереже'}])
        params=factory.return_value.__enter__.return_value.responses.create.call_args.kwargs
        self.assertNotIn('tools',params);self.assertFalse(params['store'])
        self.assertEqual(factory.call_args.kwargs['base_url'],'https://api.openai.com/v1')
        self.assertEqual(factory.call_args.kwargs['max_retries'],0)
        self.assertEqual(usage['output_tokens'],4)

class WebAndAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user=get_user_model().objects.create_user('knowledge_patient')
        cls.other=get_user_model().objects.create_user('other_patient')
        cls.article=Article.objects.create(slug='documents',title='Құжаттар',text='Жеке куәлік керек.')
    def setUp(self):
        cache.clear()
        self.client.force_login(self.user)
        self.api=APIClient();self.api.force_authenticate(self.user)

    def test_pages_require_login_and_nav_works(self):
        self.assertEqual(Client().get('/ask/').status_code,302)
        self.assertEqual(Client().get('/search/').status_code,302)
        self.assertContains(self.client.get('/search/'),'Қызметтерді іздеу')
        self.assertContains(self.client.get('/ask/'),'Емхана көмекшісі')
        self.assertEqual(self.client.get('/help/documents/').status_code,200)
        self.assertIn('no-store',self.client.get('/ask/')['Cache-Control'])

    @patch('knowledge.views.compare_search',return_value=([],1.0))
    def test_html_search_validation_and_output_escape(self,search):
        self.client.get('/search/',{'q':' '*5});search.assert_not_called()
        self.client.get('/search/',{'q':'x'*301});search.assert_not_called()
        self.client.get('/search/',{'q':'ЭКГ'});search.assert_called_once()

    @patch('knowledge.views.ask_for_user',return_value=result(answer='<script>bad()</script> [1]'))
    def test_form_get_and_invalid_post_never_generate_and_html_is_escaped(self,ask):
        self.client.get('/ask/');ask.assert_not_called()
        for text in (' ','x'*501): self.client.post('/ask/',{'question':text})
        ask.assert_not_called()
        response=self.client.post('/ask/',{'question':'Қандай құжат?'})
        self.assertNotContains(response,'<script>bad()</script>');self.assertContains(response,'&lt;script&gt;')

    def test_session_post_requires_csrf(self):
        client=Client(enforce_csrf_checks=True);client.force_login(self.user)
        self.assertEqual(client.post('/ask/',{'question':'Құжат?'}).status_code,403)
        self.assertEqual(client.post('/api/ask/',{'question':'Құжат?'}).status_code,403)

    @patch('knowledge.views.METHODS',{'vector':lambda q,k:[]})
    def test_search_api_validation_and_cap(self):
        for data in ({},{'q':' '},{'q':'x','method':'unknown'},{'q':'x','k':21},{'q':'x','k':0},{'q':'x'*301}):
            self.assertEqual(self.api.get('/api/search/',data).status_code,400)
        response=self.api.get('/api/search/',{'q':'ЭКГ','k':5})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data['results'],[])

    @patch('knowledge.views.ask_for_user',return_value=result())
    def test_ask_api_validation_and_auth(self,ask):
        anonymous=APIClient()
        self.assertIn(anonymous.post('/api/ask/',{'question':'Құжат?'}).status_code,(401,403))
        for data in ({},{'question':''},{'question':' '},{'question':'x'*501}):
            self.assertEqual(self.api.post('/api/ask/',data,format='json').status_code,400)
        ask.assert_not_called()
        self.assertEqual(self.api.post('/api/ask/',{'question':'Құжат?'},format='json').status_code,200)

    @patch('knowledge.service.answer',return_value=result())
    def test_persistent_limit_covers_web_and_api_and_users_are_separate(self,generate):
        for _ in range(10): ask_for_user(self.user,'Құжат?')
        with self.assertRaises(AskLimit): ask_for_user(self.user,'Артық сұрақ')
        ask_for_user(self.other,'Құжат?')
        self.assertEqual(generate.call_count,11)
        self.assertEqual(AskLog.objects.filter(user=self.user).count(),10)
        cache.clear() # restarting/clearing cache must not reset the paid-use limit
        self.assertEqual(self.api.post('/api/ask/',{'question':'Артық сұрақ'},format='json').status_code,429)

    @override_settings(RAG_REQUESTS_PER_DAY=1)
    @patch('knowledge.service.answer',return_value=result())
    def test_daily_limit_and_token_audit(self,generate):
        ask_for_user(self.user,'Құжат?')
        log=AskLog.objects.get()
        self.assertEqual((log.status,log.input_tokens,log.output_tokens),('success',20,8))
        with self.assertRaises(AskLimit): ask_for_user(self.user,'Екінші сұрақ')

    @patch('knowledge.service.answer',side_effect=RuntimeError('SECRET-do-not-render'))
    def test_provider_or_internal_errors_are_sanitized(self,generate):
        response=self.client.post('/ask/',{'question':'Құжат?'})
        self.assertEqual(response.status_code,503)
        self.assertNotContains(response,'SECRET',status_code=503)
        self.assertEqual(AskLog.objects.get().status,'error')

    @patch('knowledge.service.answer',return_value=result())
    def test_drf_rate_limit_returns_429_before_generation(self,generate):
        # Pre-fill only DRF throttle state; no paid request or test database mutation.
        from knowledge.throttling import AskThrottle
        request=SimpleNamespace(user=self.user,META={})
        throttle=AskThrottle()
        for _ in range(10): self.assertTrue(throttle.allow_request(request,None))
        response=self.api.post('/api/ask/',{'question':'Құжат?'},format='json')
        self.assertEqual(response.status_code,429);generate.assert_not_called()
