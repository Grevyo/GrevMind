"""Back up, privately verify the core-only repair, then switch with image rollback."""
import argparse,datetime,hashlib,json,os,pathlib,subprocess,sys,time
try:from .install import env_read
except ImportError:from install import env_read

def switch(run,compose,previous,candidate,health):
    try:
        run('docker','image','tag',candidate,'grevmind-core:rework')
        run(*compose,'up','-d','--no-deps','--pull','never','core')
        health()
    except BaseException:
        run('docker','image','tag',previous,'grevmind-core:rework')
        run(*compose,'up','-d','--no-deps','--pull','never','core')
        health()
        print('Previous core image restored.',flush=True)
        raise

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    base=pathlib.Path('/media/SSD-SanDisk/GrevMind');source=pathlib.Path(__file__).resolve().parents[1]
    if source!=base/'code/rework' or not os.path.ismount(base.parent) or os.geteuid()!=0:raise SystemExit('Run with sudo from the staged SSD source')
    values=env_read(source/'.env')
    if values.get('GREVMIND_ROOT')!=str(base) or values.get('CORE_IMAGE','grevmind-core:rework')!='grevmind-core:rework':raise SystemExit('Unexpected managed core configuration')
    environment=dict(os.environ);environment.update(values)
    environment.update(DOCKER_CONFIG=str(base/'config/docker-cli'),BUILDX_CONFIG=str(base/'config/docker-cli/buildx'),COMPOSE_PROJECT_NAME='grevmind-core',CORE_IMAGE='grevmind-core:profiles-candidate')
    def run(*command,**kwargs):return subprocess.run(command,check=True,env=environment,timeout=kwargs.pop('timeout',180),**kwargs)
    def image():return run('docker','inspect','-f','{{.Image}}','grevmind-core',capture_output=True,text=True).stdout.strip()
    def health():
        for attempt in range(45):
            status=run('docker','inspect','-f','{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}','grevmind-core',capture_output=True,text=True).stdout.strip()
            if status=='running|healthy':return
            if status.startswith(('exited|','dead|')):break
            if attempt%5==0:print('Waiting for core readiness: '+status,flush=True)
            time.sleep(2)
        raise RuntimeError('Core readiness failed')
    previous=image();health();env_hash=hashlib.sha256((source/'.env').read_bytes()).hexdigest()
    if not args.apply:print('Preflight passed. --apply tests and replaces only the core.');return
    run(sys.executable,str(source/'tools/backup.py'))
    compose=['docker','compose','--env-file',str(source/'.env'),'-f',str(source/'compose.yaml')]
    run(*compose,'config','-q')
    print('Building the core-only candidate. Model weights and other services are unchanged.',flush=True)
    run(*compose,'build','--pull=false','core',timeout=900)
    manifest=json.loads((source/'source-manifest.json').read_text())
    expected={name:digest for name,digest in manifest['files'].items() if name.startswith('grevmind/') and name.endswith('.py') or name in ('config/SOUL.md','config/chat.json','config/style-examples.json','config/group-style-examples.json','config/discord.json','config/surfaces.json','config/wake-lines.json')}
    script=(source/'tools/check_image_sources.py').read_text()+'\nprint("PASS: candidate core files checked="+str(verify("/app",'+repr(expected)+')))\n'
    run(*compose,'run','--rm','--no-deps','-T','--entrypoint','python','core','-B','-',input=script,text=True)
    print('Privately replaying the saved Discord conversation. No messages or audio will be sent; this can take several minutes.',flush=True)
    run(*compose,'run','--rm','--no-deps','-T','--entrypoint','python','core','-B','-',input=(source/'tools/probe_context_repair.py').read_text(),text=True,timeout=600)
    candidate=run('docker','image','inspect','-f','{{.Id}}','grevmind-core:profiles-candidate',capture_output=True,text=True).stdout.strip()
    if image()!=previous or hashlib.sha256((source/'.env').read_bytes()).hexdigest()!=env_hash:raise RuntimeError('Live core/config changed during checks; switch cancelled')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    rollback=base/'backups'/('core-profiles-'+stamp+'.json');rollback.write_text(json.dumps({'previous_core':previous,'candidate_core':candidate},indent=2)+'\n');rollback.chmod(0o600)
    environment['CORE_IMAGE']='grevmind-core:rework'
    switch(run,compose,previous,candidate,health)
    print('PASS: repaired core and separate surface profiles are live. All profiles currently use the tested Gemma model. Only core restarted.',flush=True)
    print('Rollback record: '+str(rollback),flush=True)

if __name__=='__main__':main()
