"""Install a verified idle runtime and matched core/gateways; rollback as one unit."""
import argparse,datetime,hashlib,json,os,pathlib,re,subprocess,sys,threading,time
try:from .install import env_read
except ImportError:from install import env_read

MANAGED={'llama':('grevmind-main-llama','grevmind-llama:idle-b11905'),'core':('grevmind-core','grevmind-core:rework'),'discord':('grevmind-discord-shared','grevmind-discord:shared-core'),'voice':('grevmind-discord-voice','grevmind-voice:shared-core')}
CONFIG=('config/SOUL.md','config/chat.json','config/style-examples.json','config/group-style-examples.json','config/discord.json','config/surfaces.json','config/wake-lines.json')

def validate_evidence(receipt,raw,runtime_bytes):
    if hashlib.sha256(raw).hexdigest()!=receipt['report_sha256']:raise ValueError('Reviewed GPU report changed')
    if hashlib.sha256(runtime_bytes).hexdigest()!=receipt['runtime_sha256']:raise ValueError('Runtime differs from GPU-tested source')
    data=json.loads(raw)
    if data.get('status')!='checks_passed' or data.get('restored_services') is not True or data.get('restoration_errors'):raise ValueError('GPU test/restoration did not pass')
    if data.get('candidate_image')!=receipt['runtime_image'] or not re.fullmatch(r'sha256:[0-9a-f]{64}',receipt['runtime_image']):raise ValueError('GPU-tested image differs')
    cases={case['mode']:case['evidence'] for case in data['cases']}
    if len(data['cases'])!=2 or set(cases)!={'full','without_restore'}:raise ValueError('Expected both reviewed GPU comparison modes')
    full=cases['full'];initial,restored=full['results'];without=cases['without_restore']['results'][0]
    if not 899<=full['idle_elapsed_seconds']<=1000 or full['optional_checks_woke_model'] is not False:raise ValueError('Idle/no-wake behaviour unverified')
    if initial['awake_gpu'][0]['used_mib']-full['asleep_gpu'][0]['used_mib']<1000:raise ValueError('VRAM release unverified')
    if restored['timings']['prompt_n']>=initial['timings']['prompt_n']/2 or without['timings']['prompt_n']<=restored['timings']['prompt_n']:raise ValueError('Effective restored prompt reuse unverified')
    return data

def activate(run,compose,rollback_compose,previous,candidates,set_environment,health,postcheck):
    try:
        # Existing gateways pause before the model/core protocol changes.
        run('docker','stop',MANAGED['discord'][0],MANAGED['voice'][0])
        for service in MANAGED:run('docker','image','tag',candidates[service],MANAGED[service][1])
        set_environment(True)
        run(*compose,'up','-d','--no-deps','--pull','never','llama','core')
        health('llama');health('core');postcheck()
        run(*compose,'up','-d','--no-deps','--pull','never','discord','voice')
        health('discord');health('voice')
    except BaseException:
        set_environment(False)
        for service in ('core','discord','voice'):run('docker','image','tag',previous[service],MANAGED[service][1])
        run(*rollback_compose,'up','-d','--no-deps','--pull','never','llama','core')
        health('llama');health('core')
        run(*rollback_compose,'up','-d','--no-deps','--pull','never','discord','voice')
        health('discord');health('voice')
        print('Idle deployment failed; previous environment and model/core/gateway images restored.',flush=True)
        raise

def main():
    parser=argparse.ArgumentParser();parser.add_argument('verification');parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    if not re.fullmatch(r'\d{8}T\d{6}Z',args.verification):raise SystemExit('Use the reviewed GPU verification timestamp')
    base=pathlib.Path('/media/SSD-SanDisk/GrevMind');source=pathlib.Path(__file__).resolve().parents[1]
    if source!=base/'code/rework' or not os.path.ismount(base.parent) or os.geteuid()!=0:raise SystemExit('Run with sudo from the staged SSD source')
    receipt=json.loads((base/'workspaces'/('idle-verified-'+args.verification+'.json')).read_text())
    if receipt.get('verification')!=args.verification:raise SystemExit('GPU verification receipt differs')
    report=base/'core/acceptance'/('idle-gpu-'+args.verification+'.json')
    evidence=validate_evidence(receipt,report.read_bytes(),(source/'runtime/idle_server.py').read_bytes())
    envfile=source/'.env'
    if envfile.is_symlink():raise SystemExit('Unexpected environment symlink')
    previous_raw=envfile.read_bytes();old=env_read(envfile)
    if old.get('GREVMIND_ROOT')!=str(base) or old.get('RESEARCH_ENABLED')!='1':raise SystemExit('Existing managed research-enabled configuration required')
    if old.get('CORE_IMAGE','grevmind-core:rework')!='grevmind-core:rework':raise SystemExit('Unexpected custom core image; separate review required')
    if old.get('IDLE_MANAGED')=='1':print('Idle mode is already enabled; no changes made. Live acceptance remains separate.');return
    if not json.loads((source/'config/wake-lines.json').read_text()).get('approved'):raise SystemExit('Wake lines require approval')
    settings=json.loads((source/'config/chat.json').read_text());selection=json.loads((source/'config/selection.json').read_text())
    if old.get('MAIN_GPU_UUID')!='GPU-1068090e-eccc-46cb-3923-4a81804be3b9' or settings['context_tokens']!=8192 or old.get('CONTEXT_TOKENS')!='8192':raise SystemExit('GPU/context settings differ from the reviewed P2000 8192-token test')
    model=base/'models/gguf'/selection['file']
    if model.resolve().parent!=(base/'models/gguf').resolve() or old.get('MODEL_FILE')!=selection['file'] or old.get('MODEL_ALIAS')!=selection['id'] or settings['model']!=selection['id']:raise SystemExit('Selected Gemma/configuration differs from the measured model')
    integrity=json.loads(model.with_suffix('.verified.json').read_text())
    if integrity.get('id')!=selection['id'] or integrity.get('revision')!=selection['revision'] or integrity.get('bytes')!=model.stat().st_size:raise SystemExit('Selected model integrity record differs')
    print('Checking the existing model checksum; no weights are downloaded.',flush=True)
    with model.open('rb') as handle:
        if hashlib.file_digest(handle,'sha256').hexdigest()!=integrity.get('sha256'):raise SystemExit('Selected model checksum differs')
    environment=dict(os.environ);environment.update(old)
    environment.update(DOCKER_CONFIG=str(base/'config/docker-cli'),BUILDX_CONFIG=str(base/'config/docker-cli/buildx'),COMPOSE_PROJECT_NAME='grevmind-core')
    def run(*command,**kwargs):return subprocess.run(command,check=True,env=environment,timeout=kwargs.pop('timeout',180),**kwargs)
    def inspect(container):return json.loads(run('docker','inspect',container,capture_output=True,text=True).stdout)[0]
    previous={service:inspect(container)['Image'] for service,(container,_) in MANAGED.items()}
    for service,(container,_) in MANAGED.items():
        item=inspect(container)
        if not item['State']['Running'] or service!='llama' and item['State'].get('Health',{}).get('Status')!='healthy':raise RuntimeError('Existing service is not ready: '+container)
    if previous['llama']!=evidence['images']['grevmind-main-llama']:raise RuntimeError('Model runtime changed since the reviewed test')
    if not inspect('grevmind-speech')['State']['Running']:raise RuntimeError('Lewis speech service is unavailable')
    if not args.apply:print('Preflight passed; --apply installs the verified runtime plus matching core/gateways, with rollback.');return
    run(sys.executable,str(source/'tools/backup.py'))
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup=base/'backups'/('idle-environment-'+stamp+'.env');backup.write_bytes(previous_raw);backup.chmod(0o600)
    state=base/'core/slot-cache'
    if state.is_symlink() or not state.resolve().is_relative_to((base/'core').resolve()):raise RuntimeError('Unexpected slot cache location')
    state.mkdir(mode=0o700,exist_ok=True);os.chown(state,999,1000);state.chmod(0o700)
    compose=['docker','compose','--env-file',str(envfile),'-f',str(source/'compose.yaml'),'-f',str(source/'compose.research.yaml')]
    buildfile=base/'backups'/('idle-build-'+stamp+'.json')
    buildfile.write_text(json.dumps({'services':{service:{'image':MANAGED[service][1].split(':')[0]+':idle-candidate'} for service in ('core','discord','voice')}}));buildfile.chmod(0o600)
    build=compose+['-f',str(buildfile)]
    run(*build,'config','-q');run(*build,'build','--pull=false','core','discord','voice',timeout=900)
    manifest=json.loads((source/'source-manifest.json').read_text())
    candidates={'llama':receipt['runtime_image']}
    for service in ('core','discord','voice'):
        tag=MANAGED[service][1].split(':')[0]+':idle-candidate'
        candidates[service]=run('docker','image','inspect','-f','{{.Id}}',tag,capture_output=True,text=True).stdout.strip()
    for service in MANAGED:
        if service=='llama':expected={'/opt/grevmind/idle_server.py':receipt['runtime_sha256']};python='python3'
        elif service=='core':expected={'/app/'+name:digest for name,digest in manifest['files'].items() if name.startswith('grevmind/') and name.endswith('.py') or name in CONFIG};python='python'
        elif service=='discord':expected={'/app/'+name:manifest['files'][name] for name in ('adapters/streaming.py','adapters/discord_text.py')};python='python'
        else:expected={'/app/'+name:manifest['files']['voice/'+name] for name in ('pipeline.mjs','index.mjs')};python='node'
        if python=='node':
            script='const fs=require("node:fs"),crypto=require("node:crypto");const files='+json.dumps(expected)+';for(const [p,h] of Object.entries(files)){if(crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex")!==h)throw Error("Image source differs");}console.log("PASS: voice image source checked");'
            run('docker','run','--rm','--pull','never','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--user','999:1000','--entrypoint',python,candidates[service],'-e',script)
        else:
            script='import hashlib\nfiles='+repr(expected)+'\nfor p,h in files.items():\n assert hashlib.sha256(open(p,"rb").read()).hexdigest()==h,"Image source differs"\nprint("PASS: '+service+' image source checked")\n'
            run('docker','run','--rm','--pull','never','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--user','999:1000','-i','--entrypoint',python,candidates[service],'-B','-',input=script,text=True)
    if envfile.read_bytes()!=previous_raw or any(inspect(MANAGED[service][0])['Image']!=previous[service] for service in MANAGED):raise RuntimeError('Live environment or images changed during build; deployment cancelled')
    if any(hashlib.sha256((source/name).read_bytes()).hexdigest()!=manifest['files'][name] for name in CONFIG):raise RuntimeError('Mounted configuration changed during build; deployment cancelled')
    new=dict(old,LLAMA_IMAGE=MANAGED['llama'][1],CORE_IMAGE=MANAGED['core'][1],IDLE_MANAGED='1',IDLE_SECONDS='900')
    new['MODEL_CACHE_ID']=hashlib.sha256(json.dumps({name:manifest['files'][name] for name in CONFIG},sort_keys=True).encode()).hexdigest()
    new_raw=''.join(key+'='+value+'\n' for key,value in new.items()).encode();ownership=envfile.stat()
    def set_environment(enabled):
        raw=new_raw if enabled else previous_raw;temporary=envfile.with_suffix('.idle.tmp')
        temporary.write_bytes(raw);temporary.chmod(0o600);os.chown(temporary,ownership.st_uid,ownership.st_gid);os.replace(temporary,envfile)
        for key in set(old)|set(new):environment.pop(key,None)
        environment.update(new if enabled else old)
    rollback_file=base/'backups'/('idle-images-'+stamp+'.json')
    rollback_file.write_text(json.dumps({'services':{service:{'image':image} for service,image in previous.items()}},indent=2)+'\n');rollback_file.chmod(0o600)
    def health(service):
        for attempt in range(90):
            if service=='llama':
                script='import json,urllib.request;v=json.load(urllib.request.urlopen("http://127.0.0.1:8080/health",timeout=2));assert v["status"]=="ok"'
                if environment.get('IDLE_MANAGED')=='1':checked=subprocess.run(['docker','exec',MANAGED[service][0],'python3','-B','-c',script],env=environment,capture_output=True,timeout=6)
                else:
                    # The restored legacy image does not contain Python.
                    script='import urllib.request;assert urllib.request.urlopen("http://llama:8080/health",timeout=2).status==200'
                    checked=subprocess.run(['docker','exec','grevmind-core','python','-B','-c',script],env=environment,capture_output=True,timeout=6)
                if checked.returncode==0:return
            else:
                item=inspect(MANAGED[service][0]);status=item['State'].get('Health',{}).get('Status')
                if item['State']['Running'] and status=='healthy':return
                if item['State']['Status'] in ('exited','dead'):break
            if attempt%10==0:print('Waiting for '+service+' readiness...',flush=True)
            time.sleep(1)
        raise RuntimeError(service+' readiness failed')
    def postcheck():
        print('Checking a private cold request through the actual core; no Discord messages or audio are sent.',flush=True)
        finished=threading.Event();begun=time.monotonic()
        def progress():
            while not finished.wait(30):print('Private core checks are still running; elapsed '+str(round(time.monotonic()-begun))+' seconds.',flush=True)
        worker=threading.Thread(target=progress,daemon=True);worker.start()
        try:
            run('docker','exec','-i','grevmind-core','python','-B','-',input=(source/'tools/probe_idle_deployed.py').read_text(),text=True,timeout=480)
            script=(source/'tools/probe_context_repair.py').read_text()
            run('docker','exec','-i','grevmind-core','python','-B','-',input=script,text=True,timeout=600)
        finally:finished.set();worker.join(timeout=2)
    output=base/'core/acceptance'/('idle-install-'+stamp+'.json')
    record={'status':'applying','verification':args.verification,'runtime_image':candidates['llama'],'source_commit':manifest['commit'],'images':candidates,'ttl_seconds':900,'rollback_images':str(rollback_file),'rollback_environment':str(backup),'live_user_acceptance_pending':True}
    def save_record():output.write_text(json.dumps(record,indent=2)+'\n');output.chmod(0o600);os.chown(output,999,1000)
    save_record()
    try:activate(run,compose,compose+['-f',str(rollback_file)],previous,candidates,set_environment,health,postcheck)
    except BaseException:
        record['status']='failed_or_rolled_back';save_record();raise
    record['status']='applied';save_record()
    print('PASS: 15-minute idle mode is installed with the approved wake lines. Actual user web/voice acceptance remains pending. No Discord test messages were sent.',flush=True)
    print('Install report: '+str(output),flush=True)

if __name__=='__main__':main()
