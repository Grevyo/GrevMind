"""Promote reviewed immutable images without rebuilding or repeating model tests."""
import argparse,datetime,hashlib,json,os,pathlib,re,subprocess,sys,time
try:
    from .install import env_read
    from .update_research_sources import MANAGED,promote
except ImportError:
    from install import env_read
    from update_research_sources import MANAGED,promote

CONFIG_FILES={'config/SOUL.md','config/chat.json','config/style-examples.json','config/group-style-examples.json','config/discord.json','config/surfaces.json','config/wake-lines.json'}

def runtime_files(manifest,service):
    prefix='grevmind/' if service=='core' else 'research/'
    return {name:digest for name,digest in manifest['files'].items() if name.startswith(prefix) and name.endswith(('.py','.json')) or service=='core' and name in CONFIG_FILES}

def validate(receipt,report_raw,manifest,source,verification):
    expected_name='research-sources-'+verification+'.json'
    if receipt.get('report')!=expected_name:raise ValueError('Verification report name differs')
    if hashlib.sha256(report_raw).hexdigest()!=receipt.get('report_sha256'):raise ValueError('Reviewed report changed')
    if receipt.get('publisher_policy_version')!=json.loads((source/'research/publishers.json').read_text())['version']:raise ValueError('Reviewed policy changed')
    if receipt.get('snapshot')!='research-source-images-'+receipt.get('started_utc','')+'.json':raise ValueError('Invalid pre-verification snapshot name')
    if not re.fullmatch(r'\d{8}T\d{6}Z',receipt.get('started_utc','')):raise ValueError('Invalid snapshot timestamp')
    if set(receipt.get('images',{}))!=set(MANAGED):raise ValueError('Exactly two managed images required')
    for service,digest in receipt['images'].items():
        if not re.fullmatch(r'sha256:[0-9a-f]{64}',digest):raise ValueError('Invalid immutable image ID')
        expected=runtime_files(manifest,service)
        if expected!=receipt.get('runtime_files',{}).get(service):raise ValueError('Runtime source differs from the reviewed candidate')
        for name,value in expected.items():
            path=(source/name).resolve()
            if not path.is_relative_to(source.resolve()) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=value:raise ValueError('Staged runtime file changed: '+name)
    return json.loads(report_raw)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('verification');parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    if not re.fullmatch(r'\d{8}T\d{6}Z',args.verification):raise SystemExit('Use the exact verification timestamp')
    datetime.datetime.strptime(args.verification,'%Y%m%dT%H%M%SZ')
    base=pathlib.Path('/media/SSD-SanDisk/GrevMind');source=pathlib.Path(__file__).resolve().parents[1]
    if source!=base/'code/rework' or not os.path.ismount(base.parent):raise SystemExit('STOP: staged source and mounted SSD required')
    if os.geteuid()!=0:raise SystemExit('STOP: run the promotion with sudo in your Zima terminal')
    receipt=json.loads((base/'workspaces'/('research-promotion-'+args.verification+'.json')).read_text())
    report=(base/'core/acceptance'/('research-sources-'+args.verification+'.json')).read_bytes()
    manifest=json.loads((source/'source-manifest.json').read_text());data=validate(receipt,report,manifest,source,args.verification)
    sys.path.insert(0,str(source));from tools.probe_source_quality import validate_cases
    validate_cases(data['cases'])
    values=env_read(source/'.env')
    if values.get('RESEARCH_ENABLED')!='1' or values.get('CORE_IMAGE','grevmind-core:rework')!='grevmind-core:rework' or values.get('GREVMIND_ROOT')!=str(base):raise SystemExit('STOP: existing managed research profile required')
    snapshot=json.loads((base/'backups'/receipt['snapshot']).read_text());previous=snapshot['images']
    environment=dict(os.environ);environment.pop('CORE_IMAGE',None);environment.update(values)
    environment.update(DOCKER_CONFIG=str(base/'config/docker-cli'),BUILDX_CONFIG=str(base/'config/docker-cli/buildx'),COMPOSE_PROJECT_NAME='grevmind-core')
    def run(*command,**kwargs):return subprocess.run(command,check=True,env=environment,timeout=kwargs.pop('timeout',180),**kwargs)
    def image(container):return run('docker','inspect','-f','{{.Image}}',container,capture_output=True,text=True).stdout.strip()
    def unchanged():
        if hashlib.sha256((source/'.env').read_bytes()).hexdigest()!=snapshot['env_sha256']:raise RuntimeError('Environment changed since verification; review required')
        if any(image(MANAGED[service][0])!=previous[service] for service in MANAGED):raise RuntimeError('Live images changed since verification; review required')
    def health(container):
        for _ in range(45):
            status=run('docker','inspect','-f','{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}',container,capture_output=True,text=True).stdout.strip()
            if status=='running|healthy':return
            time.sleep(2)
        raise RuntimeError('Service not healthy: '+container)
    unchanged()
    if not args.apply:print('Reviewed report/source checks passed. --apply promotes only the recorded core/research images.');return
    run(sys.executable,str(source/'tools/backup.py'))
    for service,digest in receipt['images'].items():
        expected=receipt['runtime_files'][service]
        script=(source/'tools/check_image_sources.py').read_text()+'\nprint("PASS: reviewed image files checked="+str(verify("/app",'+repr(expected)+')))\n'
        run('docker','run','--rm','--pull','never','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--user','999:1000','--pids-limit','32','--memory','128m','--cpus','0.5','-i','--entrypoint','python',digest,'-B','-',input=script,text=True,timeout=90)
    unchanged()
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    rollback=base/'backups'/('research-promotion-'+stamp+'.json');rollback.write_text(json.dumps({'previous_images':previous,'new_images':receipt['images'],'reviewed_report_sha256':receipt['report_sha256'],'verification':args.verification},indent=2)+'\n');rollback.chmod(0o600)
    compose=['docker','compose','--env-file',str(source/'.env'),'-f',str(source/'compose.yaml'),'-f',str(source/'compose.research.yaml')]
    def connected():
        script='import json,urllib.request\nwith urllib.request.urlopen("http://research:8003/health",timeout=5) as r: value=json.load(r)\nassert value.get("publisher_policy_version")=='+repr(receipt['publisher_policy_version'])+'\nprint("PASS: deployed core reaches the reviewed research policy")\n'
        run('docker','exec','-i','grevmind-core','python','-B','-',input=script,text=True,timeout=15)
    promote(run,compose,previous,receipt['images'],health,postcheck=connected)
    print('Reviewed research images are live. No rebuild or model benchmark was repeated; model/search/Discord/voice containers were not restarted.',flush=True)
    print('Rollback image record: '+str(rollback),flush=True)

if __name__=='__main__':main()
