"""Test separate source-policy images before promoting only research/core; image rollback."""
import argparse,datetime,json,os,pathlib,shutil,subprocess,sys,time
try:
    from .install import env_read
except ImportError:
    from install import env_read

MANAGED={'core':('grevmind-core','grevmind-core:rework'),'research':('grevmind-research','grevmind-research:local')}

def promote(run,compose,previous,candidates,health,postcheck=None):
    """Never leave changed runtime tags/containers behind after a failed promotion."""
    try:
        for service in MANAGED:run('docker','image','tag',candidates[service],MANAGED[service][1])
        run(*compose,'up','-d','--no-deps','--pull','never','research','core')
        for container,_ in MANAGED.values():health(container)
        if postcheck:postcheck()
    except BaseException:
        for service in MANAGED:run('docker','image','tag',previous[service],MANAGED[service][1])
        run(*compose,'up','-d','--no-deps','--pull','never','research','core')
        for container,_ in MANAGED.values():health(container)
        print('Source update failed. Previous core/research images restored; reports retained.',flush=True)
        raise

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');parser.add_argument('--verify-only',action='store_true');args=parser.parse_args()
    if args.verify_only and not args.apply:raise SystemExit('--verify-only requires --apply for backup and isolated candidate checks')
    source=pathlib.Path(__file__).resolve().parents[1];base=pathlib.Path('/media/SSD-SanDisk/GrevMind')
    if source!=base/'code/rework' or not os.path.ismount(base.parent):raise SystemExit('STOP: use the staged source on mounted SSD-SanDisk')
    values=env_read(source/'.env')
    if values.get('RESEARCH_ENABLED')!='1':raise SystemExit('STOP: this updater requires an already enabled research profile')
    if values.get('CORE_IMAGE','grevmind-core:rework')!='grevmind-core:rework':raise SystemExit('STOP: custom core image requires separate review')
    if shutil.disk_usage(base).free<2*1024**3:raise SystemExit('STOP: insufficient SSD space')
    if os.geteuid()!=0:raise SystemExit('STOP: run this updater with sudo in your Zima terminal')
    environment=dict(os.environ);environment.pop('CORE_IMAGE',None);environment.update(values)
    environment.update(DOCKER_CONFIG=str(base/'config/docker-cli'),BUILDX_CONFIG=str(base/'config/docker-cli/buildx'),COMPOSE_PROJECT_NAME='grevmind-core')
    if values.get('GREVMIND_ROOT')!=str(base):raise SystemExit('STOP: unexpected GrevMind storage root')
    def run(*args,**kwargs):return subprocess.run(args,check=True,env=environment,timeout=kwargs.pop('timeout',180),**kwargs)
    def image(container):return run('docker','inspect','-f','{{.Image}}',container,capture_output=True,text=True).stdout.strip()
    def health(container):
        for _ in range(45):
            checked=run('docker','inspect','-f','{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}',container,capture_output=True,text=True).stdout.strip()
            if checked=='running|healthy':return
            if checked.startswith(('exited|','dead|')):break
            time.sleep(2)
        raise RuntimeError('Service not healthy: '+container)
    previous={service:image(container) for service,(container,_) in MANAGED.items()}
    for container,_ in MANAGED.values():health(container)
    if not args.apply:
        print('Preflight passed. --apply backs up, tests isolated candidates, then promotes only core/research.');return
    # Backup before image/build/container changes. No secret values are logged or passed as arguments.
    run(sys.executable,str(source/'tools/backup.py'))
    pathlib.Path(environment['DOCKER_CONFIG']).mkdir(parents=True,exist_ok=True)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    rollback=base/'backups'/('research-source-images-'+stamp+'.json');rollback.write_text(json.dumps({'images':previous,'env_sha256':__import__('hashlib').sha256((source/'.env').read_bytes()).hexdigest()},indent=2)+'\n');rollback.chmod(0o600)
    for service in MANAGED:run('docker','image','tag',previous[service],MANAGED[service][1].split(':')[0]+':before-sources-'+stamp)
    compose=['docker','compose','--env-file',str(source/'.env'),'-f',str(source/'compose.yaml'),'-f',str(source/'compose.research.yaml')]
    candidate=compose+['-f',str(source/'compose.sources.yaml')]
    try:
        run(*candidate,'config','-q')
        run(*candidate,'build','--pull=false','core','research-candidate',timeout=900)
        manifest=json.loads((source/'source-manifest.json').read_text())
        for service,prefix in (('core','grevmind/'),('research-candidate','research/')):
            expected={name:digest for name,digest in manifest['files'].items() if name.startswith(prefix) and name.endswith(('.py','.json'))}
            script=(source/'tools/check_image_sources.py').read_text()+'\nprint("PASS: candidate image files match staged manifest; checked="+str(verify("/app",'+repr(expected)+')))\n'
            run(*candidate,'run','--rm','--no-deps','-T','--entrypoint','python',service,'-B','-',input=script,text=True,timeout=90)
        run(*candidate,'up','-d','--no-deps','--pull','never','research-candidate');health('grevmind-research-sources-candidate')
        print('Checking isolated candidate sources; current bot/core/research remain running. No Discord messages are posted.',flush=True)
        policy=str(json.loads((source/'research/publishers.json').read_text())['version'])
        run(*candidate,'run','--rm','--no-deps','-T','--entrypoint','python','-e','RESEARCH_URL=http://research-candidate:8003','-e','RESEARCH_EXPECTED_POLICY_VERSION='+policy,'core','-',input=(source/'tools/probe_source_quality.py').read_text(),text=True,timeout=900)
        if args.verify_only:
            print('Candidate checks completed without promotion. Review actual relevance and replies before approving a live switch; production services are unchanged.',flush=True)
            return
        candidates={service:run('docker','image','inspect','-f','{{.Id}}',MANAGED[service][1].split(':')[0]+':sources-candidate',capture_output=True,text=True).stdout.strip() for service in MANAGED}
        # Abort rather than overwrite an intervening operator deployment/config change.
        if any(image(MANAGED[service][0])!=previous[service] for service in MANAGED):raise RuntimeError('Live images changed during checks; update stopped')
        if __import__('hashlib').sha256((source/'.env').read_bytes()).hexdigest()!=json.loads(rollback.read_text())['env_sha256']:raise RuntimeError('Environment changed during checks; update stopped')
        promote(run,compose,previous,candidates,health)
        print('PASS: improved source policy promoted to core/research. Model, search, Discord and voice containers were not restarted. Review the saved replies; source selection does not prove every claim.',flush=True)
        print('Rollback image record: '+str(rollback),flush=True)
    finally:
        # Only this updater owns the uniquely named candidate service. No project-wide down/prune.
        subprocess.run(candidate+['rm','-s','-f','research-candidate'],check=False,env=environment,timeout=120)

if __name__=='__main__':main()
