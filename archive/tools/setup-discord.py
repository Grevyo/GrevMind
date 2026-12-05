#!/usr/bin/env python3
"""Deploy only the isolated GrevMind Discord text service; never print its token."""
import json,os,pathlib,shutil,subprocess,time
B=pathlib.Path('/media/SSD-SanDisk/GrevMind')
def run(*args,**kw):return subprocess.run(args,check=True,timeout=kw.pop('timeout',180),**kw)
def main():
    if os.geteuid()!=0:raise SystemExit('Run with sudo python3')
    if not os.path.ismount('/media/SSD-SanDisk'):raise SystemExit('STOP: SanDisk is not mounted')
    # ZimaOS has a read-only /root. Keep client/buildx state on the SSD;
    # this changes only this installer's environment, not the Docker daemon.
    docker_config=B/'config/docker-cli'
    docker_config.mkdir(mode=0o700,exist_ok=True)
    os.chown(docker_config,999,1000);os.chmod(docker_config,0o700)
    os.environ['DOCKER_CONFIG']=str(docker_config)
    os.environ['BUILDX_CONFIG']=str(docker_config/'buildx')
    credential=B/'config/discord-bot.json'
    config=json.loads(credential.read_text())
    if config.get('application_id')!='1564251766491582555' or config.get('channel_id')!='1564254849824981082':raise SystemExit('Unexpected Discord configuration')
    os.chown(credential,999,1000);os.chmod(credential,0o600)
    compose=B/'code/discord.compose.json'
    if compose.exists():raise SystemExit('Discord deployment already exists; inspect before updating')
    for name in ('grevmind-main-cpu','grevmind-ollama'):
        info=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
        if not info['State']['Running']:raise SystemExit(name+' must be running first')
    run('python3',str(B/'code/tools/test_discord.py'))
    run('python3',str(B/'code/tools/backup.py'),user=999,group=1000,extra_groups=[1000])
    base=json.loads(subprocess.check_output(['docker','inspect','grevmind-web']))[0]['Image']
    metadata=json.loads(subprocess.check_output(['docker','image','inspect',base]))[0]
    references=metadata.get('RepoDigests',[])
    if not references:raise SystemExit('Expected immutable installed web image reference; no deployment changed')
    build=B/'code/discord-build';build.mkdir(mode=0o700,exist_ok=True)
    for name in ('discord_bot.py','discord_chat_policy.py','discord_participation.py','conversation-personality.md','test_discord.py','probe_discord.py'):
        shutil.copyfile(B/'code/tools'/name,build/name)
        os.chmod(build/name,0o444)
    (build/'Dockerfile').write_text('ARG BASE_IMAGE=ghcr.io/open-webui/open-webui:v0.12.4\nFROM ${BASE_IMAGE}\nUSER root\nRUN python -m pip install --no-cache-dir --target /opt/grevmind-discord "discord.py==2.7.1" && PYTHONPATH=/opt/grevmind-discord python -m pip freeze --path /opt/grevmind-discord > /opt/grevmind-discord.lock\nENV PYTHONPATH=/opt/grevmind-discord PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1\nCOPY discord_bot.py discord_chat_policy.py discord_participation.py conversation-personality.md test_discord.py probe_discord.py /app/\nUSER 999:1000\nENTRYPOINT ["python","-B","/app/discord_bot.py"]\n')
    print('Building isolated Discord runtime; no existing service is restarted.',flush=True)
    run('docker','build','--pull=false','--build-arg','BASE_IMAGE='+references[0],'-t','grevmind-discord:local',str(build),timeout=900)
    image=json.loads(subprocess.check_output(['docker','image','inspect','grevmind-discord:local']))[0]['Id']
    state=B/'discord';state.mkdir(mode=0o700,exist_ok=True);os.chown(state,999,1000)
    volumes=[{'type':'bind','source':str(state),'target':'/state','bind':{'create_host_path':False}},
        {'type':'bind','source':str(credential),'target':'/run/grevmind-discord.json','read_only':True,'bind':{'create_host_path':False}}]
    spec={'name':'grevmind-discord','services':{'discord':{'image':image,'container_name':'grevmind-discord','user':'999:1000','restart':'unless-stopped','read_only':True,'cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],'cpus':0.5,'mem_limit':'512m','tmpfs':['/tmp:size=32m,mode=1777'],'environment':{'HOME':'/tmp'},'volumes':volumes,'networks':['grevmind'],'logging':{'driver':'none'},'healthcheck':{'test':['CMD','python','-c','import json,time; d=json.load(open("/state/status.json")); assert d["ready"] and d["channel_available"] and time.time()-d["updated"]<30'],'interval':'15s','timeout':'5s','retries':4,'start_period':'30s'}}},'networks':{'grevmind':{'external':True,'name':'grevmind_default'}}}
    os.umask(0o077);compose.write_text(json.dumps(spec,indent=2));os.chown(compose,999,1000)
    prefix=['docker','compose','-f',str(compose)]
    try:
        run(*prefix,'run','--rm','--no-deps','--entrypoint','python','discord','/app/test_discord.py')
        run(*prefix,'run','--rm','--no-deps','--entrypoint','python','discord','/app/probe_discord.py',timeout=300)
        run(*prefix,'up','-d','--pull','never')
        for _ in range(45):
            status=state/'status.json'
            if status.exists():
                d=json.loads(status.read_text())
                if d.get('ready') and d.get('channel_available') and time.time()-d.get('updated',0)<20:
                    print('PASS: GrevMind connected to Discord and can read/reply in #grevmind. No test messages posted.',flush=True)
                    print('Text chat is enabled. Voice and stream viewing are not enabled. Shared channel history stays separate from private web-chat memory.',flush=True)
                    return
            time.sleep(2)
        raise RuntimeError('Discord did not become ready with channel permissions; inspect private discord/status.json')
    except BaseException:
        run(*prefix,'stop');print('Stopped only the new Discord service after failed verification. Configuration preserved for diagnosis.',flush=True);raise
if __name__=='__main__':main()

