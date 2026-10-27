"""Research profile transaction, called after the normal SSD backup/core build."""
import json,os,pathlib,subprocess,time

def apply(base,source,environment,compose,values,envfile):
    prior=envfile.read_text();overlay=compose+['-f',str(source/'compose.research.yaml')]
    cache=base/'research/searxng-cache';cache.mkdir(parents=True,exist_ok=True);os.chown(cache,977,977);os.chmod(cache,0o700)
    def run(*args,**kwargs):return subprocess.run(args,check=True,env=environment,timeout=kwargs.pop('timeout',180),**kwargs)
    def wait():
        for _ in range(30):
            result=subprocess.run(['docker','exec','grevmind-research','python','-c',"import urllib.request; urllib.request.urlopen('http://search:8080/healthz',timeout=3)"],capture_output=True,env=environment,timeout=6)
            if result.returncode==0:return
            time.sleep(2)
        raise RuntimeError('New search service did not become ready; inspect its rotated logs')
    def probe(mode):
        run(*overlay,'run','--rm','--no-deps','-T','--entrypoint','python','-e','RESEARCH_PROBE_MODE='+mode,'core','-',
            input=(source/'tools/probe_research.py').read_text(),text=True,timeout=600)
    try:
        run(*overlay,'config','-q')
        run(*overlay,'pull','search',timeout=600)
        run(*overlay,'build','research',timeout=600)
        run(*overlay,'up','-d','--no-deps','--pull','never','search','research')
        wait();probe('online');probe('hostile')
        print('Temporarily stopping only the new GrevMind search service to verify failure handling.',flush=True)
        run('docker','stop','grevmind-search')
        try:probe('offline')
        finally:run('docker','start','grevmind-search')
        wait()
        values['RESEARCH_ENABLED']='1'
        temporary=envfile.with_suffix('.research.tmp');temporary.write_text(''.join(key+'='+value+'\n' for key,value in values.items()));os.chmod(temporary,0o600);os.chown(temporary,999,1000);temporary.replace(envfile)
        run(*overlay,'up','-d','--no-deps','--pull','never','core')
        for _ in range(30):
            checked=subprocess.run(['docker','inspect','-f','{{.State.Health.Status}}','grevmind-core'],capture_output=True,text=True,env=environment)
            if checked.returncode==0 and checked.stdout.strip()=='healthy':break
            time.sleep(2)
        else:raise RuntimeError('Research-enabled core did not become healthy')
    except Exception:
        temporary=envfile.with_suffix('.research.tmp');temporary.write_text(prior);os.chmod(temporary,0o600);os.chown(temporary,999,1000);temporary.replace(envfile)
        subprocess.run(compose+['up','-d','--no-deps','--pull','never','core'],env=environment,check=False,timeout=120)
        if not any(line.strip()=='RESEARCH_ENABLED=1' for line in prior.splitlines()):
            subprocess.run(overlay+['stop','research','search'],env=environment,check=False,timeout=120)
        print('Research enablement failed. Previous core environment restored; source and reports retained.',flush=True)
        raise
    print('Research profile enabled after isolated native-tool, live-search and stopped-search checks. No Discord test messages were sent. Review the actual replies before accepting quality.',flush=True)
