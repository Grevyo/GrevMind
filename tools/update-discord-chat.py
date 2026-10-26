#!/usr/bin/env python3
"""Validate and update Discord conversation handling, with rollback."""
import argparse,copy,datetime,json,os,pathlib,shutil,subprocess,time
B=pathlib.Path('/media/SSD-SanDisk/GrevMind')
def run(*args,**kwargs):return subprocess.run(args,check=True,timeout=kwargs.pop('timeout',180),**kwargs)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--personality-gpu',action='store_true');args=parser.parse_args()
    if os.geteuid()!=0:raise SystemExit('Run with sudo python3')
    if not os.path.ismount('/media/SSD-SanDisk'):raise SystemExit('SSD is not mounted')
    os.umask(0o077)
    config_dir=B/'config/docker-cli';config_dir.mkdir(mode=0o700,exist_ok=True)
    os.environ['DOCKER_CONFIG']=str(config_dir);os.environ['BUILDX_CONFIG']=str(config_dir/'buildx')
    if (B/'code/tools/inventory-models.py').is_file():run('python3',str(B/'code/tools/inventory-models.py'))
    status_path=B/'discord/status.json'
    if status_path.exists():
        state=json.loads(status_path.read_text())
        if state.get('active') or state.get('pending'):raise SystemExit('Wait for current Discord replies to finish, then retry.')
    run('python3',str(B/'code/tools/test_discord.py'))
    run('python3',str(B/'code/tools/backup.py'),user=999,group=1000,extra_groups=[1000])
    compose=B/'code/discord.compose.json';old=json.loads(compose.read_text());candidate=copy.deepcopy(old)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    rollback=B/('config/discord-before-chat-'+stamp+'.json');rollback.write_text(json.dumps(old,indent=2));os.chown(rollback,999,1000)
    image=json.loads(subprocess.check_output(['docker','inspect','grevmind-discord']))[0]['Image']
    run('docker','tag',image,'grevmind-discord:chat-base')
    build=B/'code/discord-chat-build';build.mkdir(mode=0o700,exist_ok=True)
    for name in ('discord_bot.py','discord_chat_policy.py','discord_chat_candidate.py','discord_participation.py','conversation-personality.md','test_discord.py','probe_discord.py'):
        shutil.copyfile(B/'code/tools'/name,build/name)
    (build/'Dockerfile').write_text('FROM grevmind-discord:chat-base\nCOPY --chown=999:1000 --chmod=0444 discord_bot.py discord_chat_policy.py discord_chat_candidate.py discord_participation.py conversation-personality.md test_discord.py probe_discord.py /app/\n')
    run('docker','build','--pull=false','-t','grevmind-discord:chat-v2',str(build),timeout=600)
    candidate['services']['discord']['image']=json.loads(subprocess.check_output(['docker','image','inspect','grevmind-discord:chat-v2']))[0]['Id']
    if args.personality_gpu:
        service=candidate['services']['discord']
        service.setdefault('environment',{}).update({'DISCORD_MAIN_MODEL':'qwen2.5:3b-instruct','DISCORD_MAIN_URL':'http://host.docker.internal:11434','DISCORD_MAIN_GPU':'true','DISCORD_PERSONALITY':'grounded'})
        service['extra_hosts']=['host.docker.internal:host-gateway']
    pending=B/'code/discord-chat-candidate.json';pending.write_text(json.dumps(candidate,indent=2));os.chown(pending,999,1000)
    prefix=['docker','compose','-f',str(pending)]
    run(*prefix,'run','--rm','--no-deps','--entrypoint','python','discord','/app/test_discord.py')
    run(*prefix,'run','--rm','--no-deps','--entrypoint','python','discord','/app/probe_discord.py',timeout=300)
    started=time.time()
    try:
        compose.write_text(json.dumps(candidate,indent=2))
        run('docker','compose','-f',str(compose),'up','-d','--pull','never','discord')
        for _ in range(45):
            if status_path.exists():
                state=json.loads(status_path.read_text())
                if state.get('ready') and state.get('channel_available') and state.get('updated',0)>started:
                    print('PASS: updated Discord bot connected. Banter stays in chat; user/assistant roles are preserved; explicitly requested user mentions are supported.',flush=True)
                    print('Shared context is preserved; the old baseline database is retained separately. Rollback: '+str(rollback),flush=True)
                    return
            time.sleep(2)
        raise RuntimeError('Updated bot did not become ready')
    except BaseException:
        compose.write_text(json.dumps(old,indent=2));run('docker','compose','-f',str(compose),'up','-d','--pull','never','discord')
        print('Previous Discord deployment restored.',flush=True);raise
if __name__=='__main__':main()

