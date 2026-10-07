"""Browser test fixture only. Never used by the production launcher."""
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
import discovery


def fixture_search(query,limit=8,page=1):
    time.sleep(.12)
    source='instagram' if 'site:instagram' in query else 'facebook' if 'site:facebook' in query else 'maps' if 'site:google' in query else 'web'
    name=next((n for n in ('Barbearia Portal','Barbearia Inconclusiva') if n in query),'Barbearia Farol de teste')
    if name=='Barbearia Inconclusiva' and source=='web' and 'site oficial' in query:raise TimeoutError('Fixture: site check unavailable')
    urls={'instagram':'https://www.instagram.com/farolteste/','facebook':'https://www.facebook.com/farolteste/','maps':'https://www.google.com/maps/place/test-fixture','web':'https://booksy.com/pt-br/barbearia-farol-de-teste'}
    if name=='Barbearia Portal' and source=='web':urls['web']='https://estilo1945.example/'
    return [{'title':name+' · Osasco','url':urls[source],
             'snippet':'Negócio fictício de teste em Osasco. Corte de cabelo. Rua Exemplo, 123. (11) 99999-8888.',
             'source':source,'at':discovery.timestamp()}]


discovery.search=fixture_search
discovery.QUERY_INTERVAL=discovery.RETRY_DELAY=0
discovery.robots_allows=lambda url,cache=None:True
discovery.fetch_public=lambda url: ('<h1>Barbearia Farol de teste em Osasco</h1><p>Rua Exemplo, 123. Corte masculino R$ 35,00.</p><p>Segunda a sábado: 09:00 às 19:00</p><a href="tel:+5511999998888">Contato</a><a href="mailto:contato@farolteste.example">E-mail</a><a href="https://wa.me/5511999998888">WhatsApp</a><a href="https://booksy.com/pt-br/barbearia-farol-de-teste">Agendamento</a><img src="https://images.example/foto.jpg" alt="Ilustração do teste">',url)
discovery.service_status=lambda:{'available':True,'provider':'Fixture de teste','maps_api':False,'sources':{}}
server.main()
