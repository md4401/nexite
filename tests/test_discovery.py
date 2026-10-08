import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
import discovery


def result(name='Barbearia Farol de teste', url='https://www.instagram.com/farolteste/', snippet='Barbearia em Osasco. Corte de cabelo. Rua de teste, 123. (11) 99999-8888'):
    return {'title':name,'url':url,'snippet':snippet,'source':discovery.source_type(url),'at':discovery.timestamp()}


class SearchTests(unittest.TestCase):
    def setUp(self):
        for name in ('QUERY_INTERVAL','RETRY_DELAY'):
            pacing=patch.object(discovery,name,0);pacing.start();self.addCleanup(pacing.stop)
        self.temp=tempfile.TemporaryDirectory()
        self.old=server.DB_PATH
        server.DB_PATH=Path(self.temp.name)/'search.sqlite3'
        server.init_db()
        self.service=discovery.DiscoveryService(server.connect,server.new_lead,server.store_lead,server.event)
        self.service.init()

    def tearDown(self):
        if self.service.worker:self.service.worker.join(5)
        server.DB_PATH=self.old
        self.temp.cleanup()

    def test_domain_classification_not_spoofable(self):
        self.assertEqual(discovery.source_type('https://instagram.com.evil.example/profile'),'web')
        self.assertEqual(discovery.source_type('https://www.instagram.com/profile/'),'instagram')
        self.assertEqual(discovery.source_type('https://www.google.com/maps/place/example'),'maps')
        self.assertEqual(discovery.clean_url('javascript:alert(1)'), '')
        self.assertEqual(discovery.clean_url('https://loja.example/?add-to-cart=123'),'')
        self.assertEqual(discovery.clean_url('https://loja.example/?add%2Dto%2Dcart=123'),'')
        for url in ('https://br.todosnegocios.com/negocio','https://guiafacil.com/site/negocio','https://linkedin.com/company/negocio'):
            self.assertTrue(discovery.on_domain(discovery.domain(url),discovery.SOCIAL+discovery.DIRECTORIES))

    def test_private_fetches_are_blocked(self):
        with self.assertRaises(ValueError):
            discovery.safe_url('http://127.0.0.1:8788/api/state')
        with self.assertRaises(ValueError):
            discovery.safe_url('http://192.168.0.1/')

    def test_generic_lists_and_social_posts_are_not_businesses(self):
        self.assertEqual(discovery.candidate_name(result('10 melhores barbearias em Osasco'),'Osasco'),'')
        self.assertEqual(discovery.candidate_name(result('Barbearia Farol de teste (@farolteste) - Instagram'),'Osasco'),'Barbearia Farol de teste')
        self.assertFalse(discovery.profile_result(result(url='https://instagram.com/reel/abc/')))
        self.assertEqual(discovery.candidate_name(result('Barbearia | Presidente Altino, Osasco'),'Osasco'),'')
        self.assertEqual(discovery.candidate_name(result('HC Recovery| Sua Barbearia em Osasco (@hc ...'),'Osasco'),'HC Recovery')

    def test_neighboring_names_in_snippet_do_not_merge_businesses(self):
        neighbor=result('Outra Barbearia | Osasco SP - FacebookBarbearia Osasco | Osasco SP - Facebook',snippet='Barbearia Osasco mencionada em um resultado vizinho')
        self.assertFalse(discovery.result_matches('Barbearia Osasco',neighbor,'Osasco'))
        self.assertFalse(discovery.own_domain_candidate('Barbearia Osasco','https://haddockbarbearia.com'))
        self.assertTrue(discovery.result_matches('Barbearia Farol',result('Barbearia Farol (@farol) - Instagram'),'Osasco'))
        self.assertFalse(discovery.result_matches('Barbearia Rocha',result('Barbearia Rocha',url='https://barbeiroagenda.com.br/rocha/',snippet='Barbearia em Porto Alegre. (51) 99999-8888'),'Osasco'))
        self.assertFalse(discovery.result_matches('Barbearia Rocha',result('Espaço Rocha Reis em Osasco',url='https://booksy.com/rocha-reis/'),'Osasco'))

    def test_schema_requires_matching_business_and_city(self):
        data={'@type':'HairSalon','name':'Barbearia Farol de teste','address':{'streetAddress':'Rua de teste, 100','addressLocality':'Osasco'},'telephone':'11999990000'}
        text='<script type="application/ld+json">'+json.dumps(data)+'</script>'
        facts,_=discovery.extract_page_facts(text,'https://farol.example','Barbearia Farol de teste','Osasco')
        self.assertEqual(len(facts),2)
        self.assertTrue(all(not f['verified'] for f in facts))
        other,_=discovery.extract_page_facts(text,'https://farol.example','Barbearia Farol de teste','Campinas')
        self.assertEqual(other,[])

    def test_imported_suggestions_never_confirm_facts_or_consent(self):
        candidate={'name':'Barbearia Farol de teste','sources':[result()], 'facts':discovery.suggested_facts('Barbearia Farol de teste',[result()],'Osasco'), 'website_candidates':[], 'website_assessment':'social_only','assessment_label':'Somente perfil encontrado','score':70,'maps_url':'https://www.google.com/maps/search/?api=1&query=farol'}
        candidate['website_check_complete']=True
        job={'id':'testjob','city':'Osasco','segment':'Barbearias','added':0,'updated':0}
        self.service.import_candidate(job,candidate)
        with server.connect() as db:
            lead=server.get_lead(db,candidate['lead_id'])
        self.assertFalse(lead['consent']['allowed'])
        self.assertTrue(all(not f['verified'] for f in lead['facts']))
        self.assertEqual(lead['website_state'],'unknown')
        self.assertTrue(server.blockers(lead))
        self.assertEqual(job['added'],1)
        self.service.import_candidate(job,candidate)
        self.assertEqual(job['updated'],1)
        job['results']=[]
        self.service.import_candidate(job,candidate,checkpoint=True)
        self.assertEqual(self.service.read(job['id'])['results'][0]['lead_id'],candidate['lead_id'])
        with server.connect() as db:
            self.assertEqual(len(list(db.execute('SELECT id FROM leads'))),1)

    def test_google_places_uses_mask_and_keeps_key_out_of_url(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def read(self,*a):return b'{"places":[{"id":"place-test"}]}'
        with patch.dict('os.environ',{'GOOGLE_MAPS_API_KEY':'fake-test-key'}),patch('discovery.request.urlopen',return_value=Response()) as call:
            places=discovery.maps_places('Barbearias Osasco',5)
        req=call.call_args.args[0]
        self.assertEqual(req.full_url,'https://places.googleapis.com/v1/places:searchText')
        self.assertNotIn('fake-test-key',req.full_url)
        self.assertIn('places.id',req.get_header('X-goog-fieldmask'))
        self.assertEqual(places[0]['id'],'place-test')

    def test_restart_marks_unfinished_job_interrupted(self):
        with server.connect() as db:
            self.service.save(db,{'id':'unfinished','status':'running','results':[]})
        self.service.init()
        self.assertEqual(self.service.read('unfinished')['status'],'interrupted')

    def test_worker_completes_with_persisted_sources(self):
        job={'id':'testworker','status':'queued','progress':0,'phase':'','city':'Osasco','segment':'Barbearias','neighborhood':'','sources':['web','instagram'],'limit':1,'auto_import':True,'lead_id':'','created_at':discovery.timestamp(),'ended_at':None,'results':[],'warnings':[],'queries':0,'added':0,'updated':0,'source_counts':dict.fromkeys(discovery.SOURCE_NAMES,0)}
        with patch('discovery.search',return_value=[result()]),patch('discovery.robots_allows',return_value=False):
            self.service.run(job,threading.Event())
        saved=self.service.read('testworker')
        self.assertEqual(saved['status'],'completed')
        self.assertEqual(saved['added'],1)
        self.assertEqual(saved['progress'],100)
        self.assertTrue(saved['results'][0]['lead_id'])

    def test_maps_snippets_do_not_enter_facts(self):
        maps=result(url='https://www.google.com/maps/place/test',snippet='Rua secreta, 100. (11) 99999-9999')
        self.assertEqual(discovery.suggested_facts('Teste',[maps],'Osasco'),[])

    def test_public_crawl_extracts_contacts_and_compares_pending_evidence(self):
        home='https://farolteste.example/'
        html='<h1>Barbearia Farol de teste em Osasco</h1><a href="/contato">Contato</a><img src="/foto.jpg" alt="Fachada"><a href="http://127.0.0.1/private">Privado</a>'
        contact='<h1>Contato</h1><p>Segunda a sábado: 09:00 às 19:00</p><p>Corte masculino R$ 35,00 e barba.</p><a href="tel:+5511999998888">Telefone</a><a href="mailto:contato@farolteste.example">Email</a><a href="https://wa.me/5511999998888">WhatsApp</a><a href="https://booksy.com/pt-br/farolteste">Agendar</a><a href="/">Home</a>'
        candidate={'name':'Barbearia Farol de teste','sources':[result(url=home)],'facts':discovery.suggested_facts('Barbearia Farol de teste',[result()],'Osasco'),'website_candidates':[home]}
        def fetch(url):return (contact if url.endswith('/contato') else html),url
        with patch('discovery.robots_allows',return_value=True),patch('discovery.fetch_public',side_effect=fetch) as read:
            discovery.enrich_public(candidate,'Osasco',8,threading.Event())
        self.assertEqual(read.call_count,2)
        self.assertEqual(candidate['pages_read'],2)
        self.assertEqual({d['kind'] for d in candidate['details']},{'email','whatsapp','booking','price','image'})
        self.assertTrue(any(f['field']=='hours' for f in candidate['facts']))
        self.assertTrue(any(e['field']=='phone' and e['count']==2 for e in candidate['evidence']['agreement']))
        self.assertTrue(all(not f['verified'] for f in candidate['facts']))
        self.assertEqual(discovery.public_link('http://127.0.0.1/'),'')
        other=discovery.extract_public_page('<h1>Outro negócio</h1><a href="tel:11900000000">Telefone</a>',home,candidate['name'],'Osasco')
        self.assertEqual(other[0],[])
        distant=discovery.extract_public_page('<h1>Barbearia Farol de teste</h1><p>Porto Alegre (51) 99999-8888</p>',home,candidate['name'],'Osasco')
        self.assertEqual(distant[0],[])
        schema={'@type':'HairSalon','name':candidate['name'],'address':{'addressLocality':'Campinas'},'telephone':'11900000000'}
        self.assertEqual(discovery.extract_public_page('<script type="application/ld+json">'+json.dumps(schema)+'</script>',home,candidate['name'],'Osasco',True)[0],[])
        facts=[{'field':'phone','value':'11999998888','source':home},{'field':'phone','value':'+55 11 99999-8888','source':home+'contato'},{'field':'phone','value':'11900000000','source':'https://facebook.com/test'}]
        evidence=discovery.compare_evidence(facts)
        self.assertEqual(evidence['agreement'],[])
        self.assertEqual(len(evidence['conflicts']),1)

    def test_retry_pagination_and_budget_are_bounded(self):
        job={'id':'retry','limit':50,'queries':0,'max_queries':2}
        with patch('discovery.search',side_effect=[TimeoutError(),[result()]]) as call:
            rows,warning=self.service.query('Barbearias Osasco','web',job,2)
            self.assertEqual(len(rows),1);self.assertIsNone(warning)
            self.assertEqual(call.call_args.args,('Barbearias Osasco',30,2))
            self.assertEqual(job['queries'],2);self.assertEqual(job['retries'],1)
            self.assertIn('Orçamento',self.service.query('Outro','web',job)[1])
            self.assertEqual(call.call_count,2)

    def test_empty_results_are_distinct_from_provider_failures(self):
        from ddgs.exceptions import DDGSException
        with patch('ddgs.DDGS') as provider:
            provider.return_value.text.side_effect=DDGSException('No results found.')
            self.assertEqual(discovery.search('consulta sem resultado'),[])
            self.assertEqual(provider.call_args.kwargs['timeout'],15)
            self.assertEqual(provider.return_value.text.call_args.kwargs['backend'],'google,duckduckgo,brave,mojeek,yahoo')
        with patch('ddgs.DDGS') as provider:
            provider.return_value.text.side_effect=DDGSException('Network error')
            with self.assertRaises(DDGSException):discovery.search('consulta indisponível')

    def test_provider_failures_are_explained_and_retries_wait(self):
        from ddgs.exceptions import DDGSException
        for reason,expected in [('HTTP 429','limite temporário'),('403 Forbidden','acesso bloqueado'),('ConnectError 10061','falha de conexão'),('certificate verify failed','conexão segura')]:
            self.assertIn(expected,discovery.search_failure(DDGSException(reason)))
        stop=threading.Event();job={'id':'paced','queries':0,'limit':1,'max_queries':10}
        with patch.dict(discovery.RUNNING,{'paced':stop}),patch.object(discovery,'QUERY_INTERVAL',1),patch.object(discovery,'RETRY_DELAY',5),patch.object(stop,'wait',return_value=False) as wait,patch('discovery.search',side_effect=DDGSException('HTTP 429 secret-token')):
            _,warning=self.service.query('Barbearias Osasco','maps',job)
        self.assertEqual([c.args[0] for c in wait.call_args_list],[1,5])
        self.assertIn('Google Maps (busca pública)',warning);self.assertIn('limite temporário',warning)
        self.assertNotIn('secret-token',warning);self.assertNotIn('DDGSException',warning)
        stop.set()
        with patch.dict(discovery.RUNNING,{'paced':stop}),patch('discovery.search') as search:
            self.service.query('Cancelada','web',job)
        search.assert_not_called()
        with patch.object(self.service,'ensure_worker'):
            serial=self.service.start({'city':'Osasco','segment':'Barbearias','sources':['web'],'limit':1,'auto_import':False})
        serial['candidates']=[{'name':'Barbearia Farol de teste','sources':[result()]}]
        concurrency={'active':0,'peak':0};lock=threading.Lock()
        def counted(query,limit=8,page=1):
            with lock:
                concurrency['active']+=1;concurrency['peak']=max(concurrency['peak'],concurrency['active'])
            threading.Event().wait(.01)
            with lock:concurrency['active']-=1
            return [result()]
        with patch('discovery.search',side_effect=counted),patch('discovery.robots_allows',return_value=False):
            self.service.run(serial,threading.Event())
        self.assertEqual(concurrency['peak'],1)

    def test_structured_sites_contact_routes_and_robots_cache(self):
        name='Barbearia Farol de teste';home='https://farolteste.example/'
        schema={'@type':'HairSalon','name':name,'address':{'addressLocality':'Osasco'},
                'sameAs':['https://estilo1945.example/'],'email':'contato@farolteste.example'}
        html='<script type="application/ld+json">'+json.dumps(schema)+'</script><a href="https://marca1945.example/">Nosso site</a><img src="/foto.jpg" alt>'
        _,links,details,_=discovery.extract_public_page(html,home,name,'Osasco')
        self.assertEqual({d['value'] for d in details if d['kind']=='website'}, {'https://estilo1945.example/','https://marca1945.example/'})
        self.assertTrue(any(d['kind']=='email' for d in details))
        candidate={'name':name,'sources':[result(url=home)],'facts':[],'website_candidates':[]}
        root='<h1>'+name+'</h1><a href="/contato">Contato</a>'
        contact='<h1>'+name+' em Osasco</h1><a href="tel:11999998888">Telefone</a>'
        with patch('discovery.robots_allows',return_value=True),patch('discovery.fetch_public',side_effect=lambda url: (contact if url.endswith('/contato') else root,url)):
            discovery.enrich_public(candidate,'Osasco',12,threading.Event())
        self.assertEqual(candidate['pages_read'],1)
        self.assertTrue(any(f['field']=='phone' for f in candidate['facts']))
        coverage=discovery.research_coverage(candidate)
        self.assertIn('Telefone',coverage['found']);self.assertIn('Preços',coverage['missing'])
        redirected={'name':name,'sources':[result(url=home)],'facts':[],'website_candidates':[]}
        def redirect(url):
            if url.endswith('/contato'):return '<a href="tel:11900000000">Contato</a>','https://outro.example/contato'
            return '<h1>'+name+' em Osasco</h1><a href="/contato">Contato</a>',url
        with patch('discovery.robots_allows',return_value=True),patch('discovery.fetch_public',side_effect=redirect):
            discovery.enrich_public(redirected,'Osasco',12,threading.Event())
        self.assertFalse(any(f['field']=='phone' for f in redirected['facts']))
        directory={'name':name,'sources':[result(url='https://booksy.com/pt-br/123_farolteste')],'facts':[],'website_candidates':[]}
        navigation='<h1>'+name+' em Osasco</h1><a href="/pt-br/s/outros/osasco">Serviços</a><a href="/pt-br/s">Buscar</a><a href="/pt-br/account/appointments">Conta</a><a href="https://instagram.com/booksybiz/">Instagram</a>'
        with patch('discovery.robots_allows',return_value=True),patch('discovery.fetch_public',return_value=(navigation,directory['sources'][0]['url'])) as read:
            discovery.enrich_public(directory,'Osasco',12,threading.Event())
        self.assertEqual(read.call_count,1)
        self.assertFalse(directory['details'])
        self.assertEqual(len(directory['sources']),1)
        cache={}
        with patch('discovery.safe_url',side_effect=lambda url:url),patch('discovery.fetch_public',return_value=('User-agent: *\nDisallow: /privado',home+'robots.txt')) as fetch:
            self.assertTrue(discovery.robots_allows(home+'contato',cache))
            self.assertFalse(discovery.robots_allows(home+'privado',cache))
            self.assertEqual(fetch.call_count,1)

    def test_legacy_deeper_queries_detect_sites_on_later_pages(self):
        with patch.object(self.service,'ensure_worker'):
            job=self.service.start({'city':'Osasco','segment':'Barbearias','sources':['web'],'limit':1,'auto_import':True})
        self.assertEqual((job['page_limit'],job['search_pages'],job['max_queries']),(6,1,60))
        # Existing queued jobs retain their original workflow and explicit budgets.
        job.update(workflow_version=1, page_limit=12, search_pages=2, max_queries=500)
        def search(query,limit=8,page=1):
            if 'site oficial' in query and page==2:return [result(url='https://estilo1945.example/')]
            return [result(url=f'https://instagram.com/farolteste{i}/') for i in range(40)]
        with patch('discovery.search',side_effect=search),patch('discovery.robots_allows',return_value=False):
            self.service.run(job,threading.Event())
        saved=self.service.read(job['id']);candidate=saved['results'][0]
        self.assertEqual(candidate['site_filter']['status'],'with_site');self.assertEqual(saved['added'],0)
        checks=candidate['site_checks']
        self.assertEqual(len([c for c in checks if c['purpose']=='site']),4)
        self.assertEqual(len([c for c in checks if c['purpose']=='crosscheck']),2)
        self.assertTrue({'contacts','services','hours'}.issubset({c['purpose'] for c in checks}))
        self.assertIn('Telefone',candidate['coverage']['found'])
        with patch.object(self.service,'ensure_worker'):
            incomplete=self.service.start({'city':'Osasco','segment':'Barbearias','sources':['web'],'limit':1})
        incomplete.update(workflow_version=1, search_pages=2)
        def unavailable(query,limit=8,page=1):
            if 'site oficial' in query and page==2:raise TimeoutError()
            return [result()]
        with patch('discovery.search',side_effect=unavailable),patch('discovery.robots_allows',return_value=False):
            self.service.run(incomplete,threading.Event())
        self.assertEqual(self.service.read(incomplete['id'])['results'][0]['site_filter']['status'],'unresolved')
        self.assertEqual(self.service.read(incomplete['id'])['added'],0)
        with patch.object(self.service,'ensure_worker'):
            directory=self.service.start({'city':'Osasco','segment':'Barbearias','sources':['web'],'limit':1,'auto_import':False})
        directory.update(workflow_version=1, search_pages=2)
        with patch('discovery.search',return_value=[result(url='https://guiafacil.com/site/farolteste')]),patch('discovery.robots_allows',return_value=False):
            self.service.run(directory,threading.Event())
        self.assertEqual(self.service.read(directory['id'])['results'][0]['site_filter']['status'],'no_site_found')

    def test_queue_cancel_and_resume_preserve_completed_results(self):
        with patch.object(self.service,'ensure_worker'):
            first=self.service.start({'city':'Osasco','segment':'Barbearias','limit':100,'page_limit':8,'search_pages':3,'auto_import':False})
            second=self.service.start({'city':'Osasco','segment':'Barbearias','limit':1,'auto_import':False})
            self.assertEqual(self.service.read(second['id'])['status'],'queued')
            self.service.cancel(first['id']);self.service.cancel(second['id'])
            candidate={'name':'Barbearia Farol de teste','sources':[result()]}
            completed={**candidate,'already_saved':True}
            second.update(workflow_version=1,status='interrupted',results=[completed],candidates=[candidate,{'name':'Barbearia Segundo Teste','sources':[]}])
            with server.connect() as db:self.service.save(db,second)
            self.service.resume(second['id'])
        calls=[]
        def search(query,limit=8,page=1):
            calls.append(query)
            return [result('Barbearia Segundo Teste',url='https://instagram.com/segundoteste/')]
        with patch('discovery.search',side_effect=search),patch('discovery.robots_allows',return_value=False):
            self.service.drain()
        saved=self.service.read(second['id'])
        self.assertEqual(saved['status'],'completed')
        self.assertEqual(len(saved['results']),2)
        self.assertTrue(saved['results'][0]['already_saved'])
        self.assertFalse(any('Farol' in q for q in calls))
        self.assertEqual(self.service.read(first['id'])['status'],'cancelled')
        with self.assertRaises(ValueError):self.service.start({'city':'Osasco','segment':'Barbearias','limit':101})
        with self.assertRaises(ValueError):self.service.start({'city':'Osasco','segment':'Barbearias','page_limit':17})

    def test_places_pages_and_details_are_transient_with_key_in_headers(self):
        class Response:
            def __init__(self,payload):self.payload=payload
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def read(self,*a):return json.dumps(self.payload).encode()
        pages=[Response({'places':[{'id':'one'}],'nextPageToken':'next'}),Response({'places':[{'id':'two'}]})]
        with patch.dict('os.environ',{'GOOGLE_MAPS_API_KEY':'fake-private-key'}),patch('discovery.request.urlopen',side_effect=pages) as call:
            self.assertEqual(len(discovery.maps_places('Barbearias Osasco',50)),2)
            req=call.call_args.args[0]
            self.assertEqual(json.loads(req.data)['pageToken'],'next')
            self.assertEqual(json.loads(req.data)['pageSize'],20)
            self.assertNotIn('fake-private-key',req.full_url)
        with patch.dict('os.environ',{'GOOGLE_MAPS_API_KEY':'fake-private-key'}),patch('discovery.request.urlopen',return_value=Response({'id':'one','websiteUri':'https://farolteste.example'})) as call:
            self.assertEqual(discovery.maps_details('one')['id'],'one')
            req=call.call_args.args[0]
            self.assertIn('websiteUri',req.get_header('X-goog-fieldmask'))
            self.assertNotIn('fake-private-key',req.full_url)
            with self.assertRaises(ValueError):discovery.maps_details('../private')
        with patch.dict('os.environ',{'GOOGLE_MAPS_API_KEY':'fake-private-key'}),patch('discovery.request.urlopen',side_effect=ValueError('fake-private-key')):
            with self.assertRaises(ValueError) as failure:discovery.maps_details('one')
            self.assertNotIn('fake-private-key',str(failure.exception))

    def test_resume_waits_for_cancelled_in_flight_request(self):
        entered,release=threading.Event(),threading.Event()
        def search(query,limit=8,page=1):
            entered.set();release.wait(3)
            return [result()]
        with patch('discovery.search',side_effect=search),patch('discovery.robots_allows',return_value=False):
            job=self.service.start({'city':'Osasco','segment':'Barbearias','limit':1,'sources':['web'],'auto_import':False})
            self.assertTrue(entered.wait(3))
            self.service.cancel(job['id'])
            resumed=self.service.resume(job['id'])
            self.assertEqual(resumed['status'],'queued')
            worker=self.service.worker
            release.set();worker.join(5)
        self.assertEqual(self.service.read(job['id'])['status'],'completed')
        self.assertEqual(len(self.service.read(job['id'])['results']),1)

    def test_no_site_filter_blocks_automatic_and_manual_imports(self):
        def job(identifier):
            return {'id':identifier,'status':'queued','progress':0,'phase':'','city':'Osasco','segment':'Barbearias','neighborhood':'','sources':['web','instagram'],'limit':1,'auto_import':True,'lead_id':'','created_at':discovery.timestamp(),'ended_at':None,'results':[],'warnings':[],'queries':0,'added':0,'updated':0,'source_counts':dict.fromkeys(discovery.SOURCE_NAMES,0)}
        def has_site(query,limit=8,page=1):
            return [result(url='https://estilo1945.example/')] if 'site oficial' in query else [result()]
        with patch('discovery.search',side_effect=has_site),patch('discovery.robots_allows',return_value=False):
            self.service.run(job('with-site'),threading.Event())
        found=self.service.read('with-site')
        self.assertEqual(found['results'][0]['site_filter']['status'],'with_site')
        self.assertEqual(found['added'],0)
        with self.assertRaises(ValueError):self.service.import_result('with-site',0)
        def unavailable(query,limit=8,page=1):
            if 'site oficial' in query:raise TimeoutError()
            return [result()]
        with patch('discovery.search',side_effect=unavailable),patch('discovery.robots_allows',return_value=False):
            self.service.run(job('incomplete'),threading.Event())
        self.assertEqual(self.service.read('incomplete')['results'][0]['site_filter']['status'],'unresolved')
        with self.assertRaises(ValueError):self.service.import_result('incomplete',0)
        with patch('discovery.search',return_value=[result()]),patch('discovery.robots_allows',return_value=False):
            self.service.run(job('no-site'),threading.Event())
        allowed=self.service.read('no-site')
        self.assertEqual(allowed['eligible_count'],1)
        self.assertEqual(allowed['added'],1)
        with server.connect() as db:
            lead=server.get_lead(db,allowed['results'][0]['lead_id'])
            self.assertFalse(lead['consent']['allowed'])
            lead['website_state']='exists';server.store_lead(db,lead)
        self.assertEqual(self.service.read('no-site')['eligible_count'],0)
        with self.assertRaises(ValueError):self.service.import_result('no-site',0)
        legacy={'website_assessment':'not_found','website_candidates':[]}
        self.assertEqual(discovery.website_filter(legacy)['status'],'unresolved')
        with patch.object(self.service,'ensure_worker'):
            only_web=self.service.start({'city':'Osasco','segment':'Barbearias','sources':[]})
            self.assertEqual(only_web['sources'],['web'])
            self.service.cancel(only_web['id'])


if __name__=='__main__':
    unittest.main()
