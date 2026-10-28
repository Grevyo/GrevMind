"""Candidate-container checks. Real local model; isolated histories; no Discord posts."""
import datetime,json,os,pathlib,tempfile,time,urllib.request
from grevmind.core import Core
from grevmind.history import clean
from grevmind.research import ResearchClient

class NoEligibleSources:
    def execute(self,name,arguments):
        return {'ok':False,'error':'No eligible news articles were retrieved','sources':[],
          'coverage':{'purpose':'news','publisher_count':0,'read_excerpt_count':0,'undated_count':0}}

class Trace:
    def __init__(self,client):self.client=client;self.results=[]
    def execute(self,name,arguments):
        result=self.client.execute(name,arguments)
        self.results.append({'tool':name,'arguments':dict(arguments),'result':result});return result

def validate_cases(cases):
    for item in cases:
        if item['case']=='banter':
            if item['status']!='complete' or item['calls']:raise RuntimeError('Ordinary banter must complete without external research')
            continue
        if item['status']!='complete' or len(item['calls'])!=1:raise RuntimeError('Expected one completed native lookup: '+item['case'])
        call=item['calls'][0];result=call['result']
        if item['case']=='no_eligible_sources':
            if call['tool']!='web_search' or call['arguments'].get('purpose')!='news' or result.get('ok') is not False or result.get('sources'):raise RuntimeError('No-evidence news path was not exercised')
            continue # Human review must still assess whether the words admit the missing evidence.
        if result.get('ok') is not True:raise RuntimeError('Actual source lookup failed: '+item['case'])
        if item['case']=='news':
            coverage=result.get('coverage',{});sources=result.get('sources',[])
            if call['tool']!='web_search' or call['arguments'].get('purpose')!='news' or call['arguments'].get('region')!='GB' or call['arguments'].get('news_scope')!='headlines':raise RuntimeError('Model did not select the native UK headline policy')
            if coverage.get('publisher_count',0)<2 or coverage.get('read_excerpt_count',0)<2:raise RuntimeError('UK news needs two publishers and two readable excerpts')
            if any(source.get('geographic_scope')=='other' for source in sources) or not any(source.get('geographic_scope')=='GB' and source.get('page_read') for source in sources):raise RuntimeError('UK news check needs a readable UK-section article and no explicitly foreign-section articles')
            if not any(source.get('freshness')=='within_requested_window' and source.get('date_basis')=='page_metadata' for source in sources):raise RuntimeError('News needs a page-confirmed recent date')
            if any(source.get('source_class')!='newsroom_article' for source in sources):raise RuntimeError('Ineligible news source escaped the filter')
            if 'Coverage:' not in item['reply']:raise RuntimeError('Source coverage was not displayed')
        elif item['case']=='documentation':
            if call['tool']!='read_page' or call['arguments'].get('url')!='https://docs.searxng.org/dev/search_api.html':raise RuntimeError('Official documentation was not read')
            if not any(source.get('text') for source in result.get('sources',[])):raise RuntimeError('Documentation has no readable text')
        elif call['tool']!='web_search' or call['arguments'].get('purpose')!='general':raise RuntimeError('Explicit docs search did not select general research')

def main():
    with urllib.request.urlopen(os.environ['RESEARCH_URL']+'/health',timeout=5) as response:health=json.load(response)
    if health.get('publisher_policy_version')!=int(os.environ['RESEARCH_EXPECTED_POLICY_VERSION']):raise RuntimeError('Candidate broker policy differs from staged source; no model checks run')
    cases=[];guild=json.loads(pathlib.Path('/config/discord.json').read_text())
    fixtures=[('news','GrevMind, look up the latest UK news stories today. Give me three short items and sources.'),
      ('general_search','/search Find the official llama.cpp function calling documentation.'),
      ('documentation','GrevMind, read https://docs.searxng.org/dev/search_api.html and explain how to request JSON search results.'),
      ('banter','GrevMind, you are shit at Rocket League.'),
      ('no_eligible_sources','/search Find the latest UK news stories today.')]
    with tempfile.TemporaryDirectory(prefix='source-quality-',dir='/tmp') as temporary:
        root=pathlib.Path(temporary);people=root/'people.json'
        people.write_text(json.dumps({'guild_id':guild['guild_id'],'participants':{}}));os.environ['PUBLIC_PEOPLE_CONFIG']=str(people)
        for name,prompt in fixtures:
            trace=Trace(NoEligibleSources() if name=='no_eligible_sources' else ResearchClient(os.environ['RESEARCH_URL'],os.environ['RESEARCH_API_KEY']))
            core=Core('/config',root/name,research_client=trace)
            event={'id':'sources:'+name,'server':guild['guild_id'],'channel':guild['text_channel_id'],'author':'111','speaker':'Test speaker','username':'fixture','text':prompt,'mentioned':True}
            core.observe(event,'discord-text');started=time.monotonic();first=None;pieces=[]
            for piece in core.respond([],source='discord-text',event_id=event['id']):
                if first is None:first=time.monotonic()-started
                pieces.append(piece)
            with core.db() as db:status=db.execute('SELECT status FROM routing').fetchone()[0]
            item={'case':name,'prompt':prompt,'reply':clean(''.join(pieces)),'status':status,'first_content_seconds':first,'total_seconds':time.monotonic()-started,'calls':trace.results}
            cases.append(item)
            # Console excludes article excerpts. The private report retains the evidence for review.
            print(json.dumps({**{key:value for key,value in item.items() if key!='calls'},'calls':[{'tool':call['tool'],'arguments':call['arguments'],'ok':call['result'].get('ok'),'coverage':call['result'].get('coverage'),'sources':[{key:value for key,value in source.items() if key not in ('text','snippet')} for source in call['result'].get('sources',[])]} for call in trace.results]}),flush=True)
    folder=pathlib.Path('/state/acceptance');folder.mkdir(exist_ok=True)
    path=folder/('research-sources-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps({'scope':'Isolated candidate source-quality checks; no production chats or Discord messages','cases':cases,'human_quality_review_required':True},indent=2)+'\n');path.chmod(0o600)
    print(json.dumps({'report':str(path),'discord_messages_sent':0,'semantic_quality':'human review required'}),flush=True)
    validate_cases(cases)
    print('Structural checks completed: UK-source sections, two readable excerpts, dates, general search, official page and no-evidence paths exercised. Human relevance/fact review is still required.',flush=True)

if __name__=='__main__':main()
