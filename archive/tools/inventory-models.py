#!/usr/bin/env python3
"""Read-only inventory of installed model stores; never reads environment or token files."""
import json,os,pathlib,subprocess
B=pathlib.Path('/media/SSD-SanDisk/GrevMind')
def main():
    if os.geteuid()!=0:raise SystemExit('Run with sudo python3 to inspect named model volumes')
    ids=subprocess.check_output(['docker','ps','-aq'],text=True).split()
    template='{"name":{{json .Name}},"image":{{json .Config.Image}},"mounts":{{json .Mounts}}}'
    rows=[]
    if ids:
        output=subprocess.check_output(['docker','inspect','--format',template,*ids],text=True)
        rows=[json.loads(line) for line in output.splitlines() if line.strip()]
    roots={B/'models/models',B/'chat-lab/models'}
    for row in rows:
        for mount in row.get('mounts') or []:
            if mount.get('Type') not in ('bind','volume') or not mount.get('Source'):continue
            source=pathlib.Path(mount['Source']);target=mount.get('Destination','').lower()
            if 'ollama' in row.get('image','').lower() or any(word in target for word in ('model','huggingface','.cache')):
                roots.update((source,source/'models',source/'.ollama/models',source/'ollama/models',source/'hub'))
    stores=[];seen=set()
    for root in sorted(roots,key=str):
        try:
            resolved=root.resolve()
            if resolved in seen or not root.is_dir():continue
            seen.add(resolved);names=[]
            manifests=root/'manifests'
            if manifests.is_dir():
                for file in manifests.rglob('*'):
                    if file.is_file():names.append(str(file.relative_to(manifests)))
            gguf=[file.name for file in root.glob('*.gguf') if file.is_file()]
            hf=[file.name for file in root.glob('models--*') if file.is_dir()]
            if names or gguf or hf:stores.append({'path':str(root),'ollama_manifests':sorted(names),'gguf_files':sorted(gguf),'hf_cache_entries_unverified':sorted(hf)})
        except (OSError,ValueError):continue
    report={'read_only':True,'model_downloads':False,'stores':stores,'note':'Manifest/cache presence does not verify complete weights or runtime registration.'}
    path=B/'logs/installed-model-inventory.json';path.write_text(json.dumps(report,indent=2));os.chown(path,999,1000);os.chmod(path,0o600)
    print('Read-only model inventory saved privately: '+str(len(stores))+' stores. No downloads or model changes.',flush=True)
if __name__=='__main__':main()

