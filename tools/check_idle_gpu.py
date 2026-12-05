"""Verify only: back up, isolate the existing P2000, then restore existing services."""
import argparse,datetime,hashlib,json,os,pathlib,subprocess,sys,time,urllib.request
try:from .install import env_read
except ImportError:from install import env_read

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    base=pathlib.Path('/media/SSD-SanDisk/GrevMind');source=pathlib.Path(__file__).resolve().parents[1]
    if source!=base/'code/rework' or not os.path.ismount(base.parent) or os.geteuid()!=0:raise SystemExit('Run with sudo from the staged SSD source')
    values=env_read(source/'.env');environment=dict(os.environ,DOCKER_CONFIG=str(base/'config/docker-cli'),BUILDX_CONFIG=str(base/'config/docker-cli/buildx'))
    def run(*command,**kwargs):return subprocess.run(command,check=True,env=environment,timeout=kwargs.pop('timeout',180),**kwargs)
    def inspect(name):return json.loads(run('docker','inspect',name,capture_output=True,text=True).stdout)[0]
    names=('grevmind-main-llama','grevmind-discord-shared','grevmind-discord-voice');original={name:inspect(name) for name in names}
    if not original[names[0]]['State']['Running']:raise SystemExit('Existing Gemma must be running before this probe')
    candidate='grevmind-idle-probe'
    if subprocess.run(['docker','inspect',candidate],env=environment,capture_output=True).returncode==0:raise SystemExit('A probe container already exists; do not overwrite it')
    if not args.apply:print('Preflight passed. --apply requires about 18–25 minutes and temporarily stops only GrevMind inference/text/voice. It restores them afterwards.');return
    run(sys.executable,str(source/'tools/backup.py'))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    record=base/'core/acceptance'/('idle-gpu-'+stamp+'.json');record.parent.mkdir(exist_ok=True)
    result={'scope':'P2000 verification only, no deployment','started_utc':stamp,'restored_services':False,'images':{name:item['Image'] for name,item in original.items()},'cases':[]}
    record.write_text(json.dumps(result,indent=2)+'\n');record.chmod(0o600);os.chown(record,999,1000)
    base_tag='grevmind-llama:idle-base-'+stamp;run('docker','image','tag',original[names[0]]['Image'],base_tag)
    run('docker','build','--pull=false','--build-arg','BASE_IMAGE='+base_tag,'-f',str(source/'runtime/idle.Dockerfile'),'-t','grevmind-llama:idle-candidate',str(source/'runtime'),timeout=900)
    result['candidate_image']=run('docker','image','inspect','-f','{{.Id}}','grevmind-llama:idle-candidate',capture_output=True,text=True).stdout.strip()
    digest=hashlib.sha256((source/'runtime/idle_server.py').read_bytes()).hexdigest()
    check='import hashlib;assert hashlib.sha256(open("/opt/grevmind/idle_server.py","rb").read()).hexdigest()=='+repr(digest)+';print("PASS: candidate controller image matches staged source")'
    run('docker','run','--rm','--pull','never','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--user','999:1000','--entrypoint','python3','grevmind-llama:idle-candidate','-B','-c',check)
    folder=base/'core'/('idle-probe-slots-'+stamp);folder.mkdir(mode=0o700);os.chown(folder,999,1000)
    command=original[names[0]]['Config']['Cmd'];gpu=values['MAIN_GPU_UUID']
    if gpu!='GPU-1068090e-eccc-46cb-3923-4a81804be3b9':raise RuntimeError('Unexpected primary GPU assignment')
    stopped=[]
    def cleanup_candidate():
        found=subprocess.run(['docker','inspect',candidate],env=environment,capture_output=True,text=True)
        if found.returncode==0:
            item=json.loads(found.stdout)[0]
            if (item['Config'].get('Labels') or {}).get('grevmind.idle-probe')==stamp:
                try:
                    logs=run('docker','logs','--tail','3000',candidate,capture_output=True,text=True)
                    log_path=record.with_name(record.stem+'-'+str(len(result['cases']))+'.log')
                    log_path.write_text(logs.stdout+logs.stderr);log_path.chmod(0o600);os.chown(log_path,999,1000)
                finally:run('docker','rm','-f',candidate)
    try:
        print('Beginning isolated P2000 test. Only GrevMind inference and its text/voice gateways pause; other applications stay running.',flush=True)
        for name in reversed(names):
            if original[name]['State']['Running']:
                stopped.append(name);run('docker','stop',name,timeout=60)
        for mode,restore in (('full','1'),('without_restore','0')):
            run('docker','run','-d','--name',candidate,'--label','grevmind.idle-probe='+stamp,'--pull','never','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--user','999:1000','--pids-limit','256','--memory','64g','--cpus','6','--runtime','nvidia','--tmpfs','/tmp:size=32m,mode=1777','-e','NVIDIA_VISIBLE_DEVICES='+gpu,'-e','CUDA_VISIBLE_DEVICES='+gpu,'-e','NVIDIA_DRIVER_CAPABILITIES=compute,utility','-e','IDLE_SECONDS=900','-e','RESTORE_SLOTS='+restore,'-e','PROBE_MODE='+mode,'-e','PROBE_MODEL_FILE='+values['MODEL_FILE'],'--mount','type=bind,src='+str(base/'models/gguf')+',dst=/models,readonly','--mount','type=bind,src='+str(folder)+',dst=/slots','--log-driver','local','--log-opt','max-size=10m','--log-opt','max-file=2','grevmind-llama:idle-candidate',*command)
            process=subprocess.Popen(['docker','exec','-i',candidate,'python3','-B','-'],env=environment,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            process.stdin.write((source/'tools/probe_idle_runtime.py').read_text());process.stdin.close()
            deadline=time.monotonic()+1500;data=None
            for line in process.stdout:
                print(line,end='',flush=True)
                if line.startswith('IDLE_GPU_EVIDENCE '):data=json.loads(line[len('IDLE_GPU_EVIDENCE '):])
                if time.monotonic()>deadline:process.terminate();raise RuntimeError('Probe wall-time limit exceeded')
            if process.wait(timeout=15)!=0 or data is None:raise RuntimeError('GPU idle probe failed; private container logs are available until cleanup')
            result['cases'].append({'mode':mode,'evidence':data});cleanup_candidate()
        result['status']='checks_passed'
    except BaseException:
        result['status']='checks_failed_or_interrupted';raise
    finally:
        restoration_errors=[]
        try:cleanup_candidate()
        except Exception as error:restoration_errors.append('candidate cleanup: '+type(error).__name__)
        print('Restoring the existing Gemma and gateways now.',flush=True)
        model_ready=True
        if names[0] in stopped:
            try:
                run('docker','start',names[0]);model_ready=False
                ip=next(iter(inspect(names[0])['NetworkSettings']['Networks'].values()))['IPAddress']
                for _ in range(120):
                    try:
                        with urllib.request.urlopen('http://'+ip+':8080/health',timeout=2) as response:
                            if response.status==200:model_ready=True;break
                    except (OSError,ValueError):pass
                    time.sleep(1)
                if not model_ready:restoration_errors.append('original model readiness')
            except Exception as error:
                model_ready=False;restoration_errors.append('original model restart: '+type(error).__name__)
        for name in names[1:]:
            if name in stopped and model_ready:
                try:
                    run('docker','start',name)
                    for _ in range(60):
                        state=inspect(name)['State']
                        if state.get('Running') and (state.get('Health') or {}).get('Status')=='healthy':break
                        time.sleep(1)
                    else:restoration_errors.append(name+' readiness')
                except Exception as error:restoration_errors.append(name+' restart: '+type(error).__name__)
        result['restored_services']=not restoration_errors;result['restoration_errors']=restoration_errors
        record.write_text(json.dumps(result,indent=2)+'\n');record.chmod(0o600);os.chown(record,999,1000)
        print('Probe report: '+str(record),flush=True)
        if restoration_errors:raise RuntimeError('Restoration needs attention; see the saved probe report')
    print('PASS: GPU sleep/cache checks completed; existing services restored. Idle mode has NOT been deployed. Voice may need /join again.',flush=True)
if __name__=='__main__':main()
