"""Idempotent preflight/apply. Never edits WebUI SQL or unrelated Docker services."""
import argparse,hashlib,json,os,pathlib,secrets,shutil,subprocess,sys,time,urllib.request

def env_read(path):
    values={}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip() and not line.lstrip().startswith('#'):
                key,value=line.split('=',1);values[key.strip()]=value.strip()
    return values

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');parser.add_argument('--connect-web',action='store_true');parser.add_argument('--discord',action='store_true');args=parser.parse_args()
    if (args.connect_web or args.discord) and not args.apply:raise SystemExit('Connection changes require --apply')
    source=pathlib.Path(__file__).resolve().parents[1];base=pathlib.Path('/media/SSD-SanDisk/GrevMind')
    if not os.path.ismount(base.parent):raise SystemExit('STOP: SSD is not mounted')
    if source!=base/'code/rework':raise SystemExit('Stage the checked-out source at '+str(base/'code/rework'))
    config=json.loads((source/'config/chat.json').read_text())
    if config['model']=='candidate-not-selected':raise SystemExit('STOP: no benchmark-selected conversation model; deployment refused')
    if config['url'] not in ('http://host.docker.internal:18885','http://llama:8080'):
        raise SystemExit('STOP: configure the dedicated llama.cpp endpoint, not app-store Ollama')
    selection=source/'config/selection.json'
    if not selection.exists():raise SystemExit('STOP: missing measured model selection record')
    selected=json.loads(selection.read_text())
    model=base/'models/gguf'/selected['file']
    if model.parent!=base/'models/gguf' or not model.is_file():raise SystemExit('STOP: selected model file missing or outside GGUF directory')
    if selected['id']!=config['model']:raise SystemExit('STOP: model configuration does not match selection')
    if not model.with_suffix('.verified.json').is_file():raise SystemExit('STOP: model integrity record missing')
    integrity=json.loads(model.with_suffix('.verified.json').read_text())
    if integrity.get('id')!=selected['id'] or integrity.get('revision')!=selected['revision'] or model.stat().st_size!=integrity.get('bytes'):
        raise SystemExit('STOP: model integrity record does not match the selected file')
    with model.open('rb') as handle:
        if hashlib.file_digest(handle,'sha256').hexdigest()!=integrity.get('sha256'):
            raise SystemExit('STOP: selected model checksum changed')
    if not (base/'runtime/b11905/manifest.json').exists():raise SystemExit('STOP: prepare the pinned llama.cpp runtime first')
    with subprocess.Popen(['docker','info','--format','{{.ServerVersion}}'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as check:
        output,error=check.communicate()
        if check.returncode:raise SystemExit('STOP: Docker access required in this terminal; run installer with sudo')
    envfile=source/'.env';values=env_read(envfile)
    if not args.apply:
        print('Preflight passed. No files or services changed. --apply backs up data, then applies only the core service.')
        return
    # Validation above must finish before creating state/config or changing a service.
    subprocess.run([sys.executable,str(source/'tools/backup.py')],check=True)
    os.umask(0o077)
    values.setdefault('GREVMIND_ROOT',str(base));values.setdefault('CORE_IMAGE','grevmind-core:rework')
    for key in ('WEB_API_KEY','DISCORD_API_KEY'):
        if not values.get(key):values[key]=secrets.token_hex(32)
    values.setdefault('PRIMARY_USER_ID','')
    values['MODEL_ALIAS']=config['model'];values['MODEL_FILE']=selected['file'];values['CONTEXT_TOKENS']=str(config['context_tokens'])
    values['MAIN_GPU_UUID']='GPU-1068090e-eccc-46cb-3923-4a81804be3b9'
    values['ROUTING_GPU_UUID']='GPU-f3c3308a-1edd-83b1-01f9-ad0692c5ea4b'
    text=''.join(key+'='+value+'\n' for key,value in values.items())
    if not envfile.exists() or envfile.read_text()!=text:
        tmp=envfile.with_suffix('.env.tmp');tmp.write_text(text);os.chmod(tmp,0o600);tmp.replace(envfile)
    os.chown(envfile,999,1000)
    for relative in ('core','config/private'):
        path=base/relative;path.mkdir(parents=True,exist_ok=True);os.chown(path,999,1000);os.chmod(path,0o700)
    environment=dict(os.environ,DOCKER_CONFIG=str(base/'config/docker-cli'),BUILDX_CONFIG=str(base/'config/docker-cli/buildx'))
    pathlib.Path(environment['DOCKER_CONFIG']).mkdir(parents=True,exist_ok=True)
    runtime=base/'runtime/b11905'
    shutil.copyfile(source/'runtime/context.dockerignore',runtime/'.dockerignore')
    compose=['docker','compose','--env-file',str(envfile),'-f',str(source/'compose.yaml')]
    subprocess.run(compose+['config','-q'],check=True,env=environment)
    subprocess.run(['docker','build','--pull=false','-f',str(source/'runtime/Dockerfile'),'-t','grevmind-llama:b11905-cuda12',str(runtime)],check=True,env=environment)
    subprocess.run(compose+['build','core'],check=True,env=environment)
    subprocess.run(compose+['up','-d','--pull','never','llama','core'],check=True,env=environment)
    probe="import urllib.request; print(urllib.request.urlopen('http://llama:8080/health',timeout=3).status)"
    for _ in range(60):
        checked=subprocess.run(['docker','exec','grevmind-core','python','-c',probe],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=6)
        if checked.returncode==0:break
        time.sleep(2)
    else:raise SystemExit('STOP: new model failed readiness; existing application services were not switched. Inspect rotated model logs.')
    print('Shared model/core ready. No unrelated service was restarted.',flush=True)
    if args.connect_web:
        from connect_webui import connect
        connect(base,source,environment,compose,values,envfile)
    if args.discord:
        subprocess.run(compose+['--profile','discord','build','discord'],check=True,env=environment)
        prior=subprocess.run(['docker','inspect','-f','{{.State.Running}}','grevmind-discord'],capture_output=True,text=True)
        was_running=prior.returncode==0 and prior.stdout.strip()=='true'
        if was_running:subprocess.run(['docker','stop','grevmind-discord'],check=True)
        try:
            subprocess.run(compose+['--profile','discord','up','-d','--no-deps','--pull','never','discord'],check=True,env=environment)
            for _ in range(30):
                checked=subprocess.run(['docker','inspect','-f','{{.State.Health.Status}}','grevmind-discord-shared'],capture_output=True,text=True)
                if checked.returncode==0 and checked.stdout.strip()=='healthy':break
                time.sleep(3)
            else:raise RuntimeError('New Discord gateway did not become ready')
        except Exception:
            subprocess.run(compose+['--profile','discord','stop','discord'],env=environment)
            if was_running:subprocess.run(['docker','start','grevmind-discord'],check=True)
            raise RuntimeError('Discord migration failed; previous running bot restored') from None
        print('PASS: new shared-core Discord text gateway connected. No test messages were sent.',flush=True)
    if args.connect_web and args.discord:
        for old in ('grevmind-main-cpu','grevmind-router','grevmind-agent','grevmind-ollama'):
            checked=subprocess.run(['docker','inspect','-f','{{.State.Running}}',old],capture_output=True,text=True)
            if checked.returncode==0 and checked.stdout.strip()=='true':subprocess.run(['docker','stop',old],check=True)
        print('Unused old GrevMind model/router/agent services stopped. Saved models, memories and rollback sources remain.',flush=True)
    print('Core applied. Voice remains a separately measured profile. Installer idempotency and live group/voice acceptance still need verification.',flush=True)

if __name__=='__main__':main()
