"""Reversible WebUI connection migration through its authenticated v0.12.4 APIs.

Passwords/tokens remain in memory. Never creates a session token, edits WebUI SQL,
or sends credentials to an AI provider. Run from the maintained installer.
"""
import datetime,getpass,json,os,pathlib,subprocess,time,urllib.request,urllib.error

class API:
    def __init__(self,url,token=''):self.url=url;self.token=token
    def __call__(self,path,data=None,timeout=180):
        headers={'Content-Type':'application/json'}
        if self.token:headers['Authorization']='Bearer '+self.token
        request=urllib.request.Request(self.url+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(request,timeout=timeout) as response:return json.load(response)
        except urllib.error.HTTPError as error:raise RuntimeError('Local WebUI HTTP '+str(error.code)) from None

SECTIONS=(('/openai/config','/openai/config/update'),('/ollama/config','/ollama/config/update'),
          ('/api/v1/configs/models','/api/v1/configs/models'),('/api/v1/tasks/config','/api/v1/tasks/config/update'))

def settings_transaction(api,key,backup_path,verify):
    original={get:api(get) for get,_ in SECTIONS}
    backup_path.write_text(json.dumps(original,indent=2));os.chmod(backup_path,0o600)
    desired={path:dict(value) for path,value in original.items()}
    desired['/openai/config'].update(ENABLE_OPENAI_API=True,OPENAI_API_BASE_URLS=['http://grevmind-core:8000/v1'],
      OPENAI_API_KEYS=[key],OPENAI_API_CONFIGS={'0':{'enable':True}})
    desired['/ollama/config']['ENABLE_OLLAMA_API']=False
    desired['/api/v1/configs/models'].update(DEFAULT_MODELS='grevmind',DEFAULT_PINNED_MODELS='grevmind',
      MODEL_ORDER_LIST=['grevmind'],DEFAULT_MODEL_PARAMS={})
    for field in ('ENABLE_TITLE_GENERATION','ENABLE_AUTOCOMPLETE_GENERATION','ENABLE_FOLLOW_UP_GENERATION',
                  'ENABLE_TAGS_GENERATION','ENABLE_SEARCH_QUERY_GENERATION','ENABLE_RETRIEVAL_QUERY_GENERATION','ENABLE_VOICE_MODE_PROMPT'):
        desired['/api/v1/tasks/config'][field]=False
    changed=[]
    try:
        for get,post in SECTIONS:
            if desired[get]!=original[get]:
                changed.append((get,post));api(post,desired[get])
        verify(api)
    except Exception:
        failed=[]
        for get,post in reversed(changed):
            try:api(post,original[get])
            except Exception:failed.append(get)
        if failed:raise RuntimeError('Connection migration failed and some settings need restoring from '+str(backup_path)) from None
        raise RuntimeError('Connection migration failed; previous connection settings restored') from None

def forwarding(base,source,environment):
    current=json.loads(subprocess.check_output(['docker','inspect','grevmind-web'],text=True))[0]
    if 'ENABLE_FORWARD_USER_INFO_HEADERS=true' in current['Config']['Env']:return
    labels=current['Config'].get('Labels') or {}
    files=[pathlib.Path(p) for p in labels.get('com.docker.compose.project.config_files','').split(',') if p]
    if not files or any(not p.resolve().is_relative_to(base) or not p.is_file() for p in files):
        raise RuntimeError('Cannot identify the existing GrevMind WebUI Compose source safely')
    project=labels.get('com.docker.compose.project');service=labels.get('com.docker.compose.service')
    if not project or service!='web':raise RuntimeError('Unexpected WebUI service identity')
    prefix=['docker','compose','-p',project]
    for path in files:prefix+=['-f',str(path)]
    prefix+=['-f',str(source/'config/web-forwarding.override.json')]
    subprocess.run(prefix+['config','-q'],check=True,env=environment,cwd=files[0].parent)
    subprocess.run(prefix+['up','-d','--no-deps','--pull','never','web'],check=True,env=environment,cwd=files[0].parent)
    for _ in range(60):
        try:
            with urllib.request.urlopen('http://192.168.1.2:8888/health',timeout=3) as response:
                if response.status==200:return
        except Exception:time.sleep(2)
    raise RuntimeError('WebUI did not return to readiness; its previous Compose source is unchanged')

def connect(base,source,environment,compose,values,envfile):
    api=API('http://192.168.1.2:8888')
    print('Sign in to your MAIN Open WebUI administrator account. This is not your Discord or Zima password.',flush=True)
    email=input('WebUI administrator email: ').strip();password=getpass.getpass('WebUI password (hidden): ')
    session=api('/api/v1/auths/signin',{'email':email,'password':password});password=''
    if session.get('role')!='admin' or not session.get('token') or not session.get('id'):
        raise RuntimeError('An authenticated WebUI administrator is required')
    api.token=session['token'];owner=session['id']
    if values.get('PRIMARY_USER_ID') and values['PRIMARY_USER_ID']!=owner:
        raise RuntimeError('Sign in with the already configured primary owner; its private profile was not reassigned')
    forwarding(base,source,environment)
    if values.get('PRIMARY_USER_ID')!=owner:
        values['PRIMARY_USER_ID']=owner
        temporary=envfile.with_suffix('.env.tmp');temporary.write_text(''.join(k+'='+v+'\n' for k,v in values.items()))
        os.chmod(temporary,0o600);os.chown(temporary,999,1000);temporary.replace(envfile)
        subprocess.run(compose+['up','-d','--no-deps','--pull','never','core'],check=True,env=environment)
    for _ in range(30):
        try:
            with urllib.request.urlopen('http://127.0.0.1:18884/health',timeout=2) as response:
                if response.status==200:break
        except Exception:time.sleep(1)
    else:raise RuntimeError('Shared core did not return to readiness')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    def verify(api):
        models=api('/api/models').get('data',[])
        if not any(model.get('id')=='grevmind' for model in models):raise RuntimeError('Shared model is not visible through WebUI')
        payload={'model':'grevmind','messages':[{'role':'user','content':'Say ready in one short sentence.'}],'stream':False}
        reply=api('/api/chat/completions',payload,timeout=240)
        text=reply['choices'][0]['message']['content']
        expected=json.loads((source/'config/chat.json').read_text())['model']
        if not text.strip() or 'did not complete' in text or expected not in text or 'grevmind:meta' not in text:
            raise RuntimeError('WebUI shared-model generation verification failed')
        print('PASS: authenticated WebUI generated through the shared Gemma core.',flush=True)
    try:settings_transaction(api,values['WEB_API_KEY'],base/'backups'/('web-connections-'+stamp+'.json'),verify)
    finally:api.token='';session.clear()
    print('WebUI now defaults to GrevMind. Existing chats/accounts are preserved. Background title/tag generators are disabled to keep the main model free for conversation.',flush=True)
