"""Inside the isolated GPU candidate: synthetic inference, real idle and cache reuse."""
import ctypes,json,mmap,os,pathlib,subprocess,time,urllib.request
URL='http://127.0.0.1:8080'
def api(path,data=None,key=None,timeout=180):
    headers={'Content-Type':'application/json'}
    if key:headers['X-GrevMind-Lease']=key
    request=urllib.request.Request(URL+path,data=json.dumps(data).encode() if data is not None else None,headers=headers)
    with urllib.request.urlopen(request,timeout=timeout) as response:return json.load(response)
def gpu():
    value=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,name,memory.used,power.draw','--format=csv,noheader,nounits'],text=True,timeout=10)
    return [{'uuid':row[0].strip(),'name':row[1].strip(),'used_mib':float(row[2]),'watts':None if row[3].strip() in ('N/A','[N/A]','[Not Supported]') else float(row[3])} for row in (line.split(',') for line in value.strip().splitlines())]
def residency():
    path=pathlib.Path('/models')/os.environ['PROBE_MODEL_FILE'];size=path.stat().st_size;pages=(size+mmap.PAGESIZE-1)//mmap.PAGESIZE
    with path.open('rb') as file:
        mapped=mmap.mmap(file.fileno(),0,access=mmap.ACCESS_COPY);anchor=(ctypes.c_char*1).from_buffer(mapped)
        vector=(ctypes.c_ubyte*pages)();libc=ctypes.CDLL(None,use_errno=True)
        if libc.mincore(ctypes.c_void_p(ctypes.addressof(anchor)),ctypes.c_size_t(size),vector):raise OSError(ctypes.get_errno(),'mincore failed')
        resident=sum(bool(value&1) for value in vector);del anchor;mapped.close()
    return {'model_bytes':size,'resident_pages':resident,'total_pages':pages,'resident_percent':round(100*resident/pages,2),'probe_faulted_model_pages':False}
def wait_front():
    for _ in range(50):
        try:
            if api('/health',timeout=1)['status']=='ok':return
        except (OSError,ValueError):pass
        time.sleep(0.2)
    raise RuntimeError('Candidate controller did not start')
def cycle(name):
    assert not api('/lifecycle/acquire',{'direct':False})['admitted']
    started=time.monotonic();admission=api('/lifecycle/acquire',{'direct':True});admission_seconds=time.monotonic()-started
    if not admission.get('cold'):raise RuntimeError('Expected a cold admission')
    key=admission['lease'];api('/lifecycle/wake',{'lease':key});load_seconds=time.monotonic()-started
    messages=[{'role':'system','content':'Synthetic cache test. Reply only READY.'},{'role':'user','content':'Reference numbers: '+' '.join(str(i) for i in range(100))+'. Reply READY.'}]
    prompt=api('/apply-template',{'messages':messages,'add_generation_prompt':True},key)['prompt']
    request=urllib.request.Request(URL+'/completion',data=json.dumps({'prompt':prompt,'n_predict':8,'temperature':0,'cache_prompt':True,'stream':True,'id_slot':0}).encode(),headers={'Content-Type':'application/json','X-GrevMind-Lease':key})
    first=None;timings={}
    with urllib.request.urlopen(request,timeout=180) as response:
        for line in response:
            if not line.startswith(b'data:'):continue
            raw=line[5:].strip()
            if raw==b'[DONE]':break
            value=json.loads(raw)
            if value.get('content') and first is None:first=time.monotonic()-started
            if value.get('timings'):timings=value['timings']
    completed_seconds=time.monotonic()-started
    time.sleep(10) # Hold the admission, but sample steady awake-idle rather than generation power.
    awake_gpu=gpu();api('/lifecycle/release',{'lease':key})
    result={'case':name,'admission_seconds':admission_seconds,'load_restore_seconds':load_seconds,'wake_to_first_content_seconds':first,'wake_to_complete_seconds':completed_seconds,'timings':timings,'awake_gpu':awake_gpu,'gpu_sample_idle_seconds':10}
    if first is None or not timings:raise RuntimeError('No completed synthetic model reply')
    print(json.dumps(result),flush=True);return result
def main():
    wait_front();mode=os.environ.get('PROBE_MODE','full');results=[]
    if mode=='without_restore':results.append(cycle('wake_without_restore'))
    else:
        results.append(cycle('initial_cold'))
        begun=time.monotonic();status=api('/lifecycle/status');ttl=status['ttl_seconds'];last_progress=0
        if ttl!=900:raise RuntimeError('This verification must use the real 900-second timeout')
        while time.monotonic()-begun<ttl+90:
            status=api('/lifecycle/status')
            if status['state']=='asleep':break
            elapsed=time.monotonic()-begun
            if elapsed-last_progress>=30:
                print(json.dumps({'event':'waiting_for_real_idle','elapsed_seconds':round(elapsed),'required_seconds':ttl,'state':status['state']}),flush=True);last_progress=elapsed
            time.sleep(1)
        else:raise RuntimeError('Model did not unload after the idle interval')
        idle_elapsed=time.monotonic()-begun
        if idle_elapsed<899 or status['last_error']:raise RuntimeError('Idle/cache-save verification failed')
        asleep_gpu=gpu();page_cache=residency()
        if results[0]['awake_gpu'][0]['used_mib']-asleep_gpu[0]['used_mib']<1000:raise RuntimeError('GPU memory release was not established')
        for _ in range(3):assert not api('/lifecycle/acquire',{'direct':False})['admitted']
        if api('/lifecycle/status')['state']!='asleep':raise RuntimeError('Optional checks woke the model')
        results.append(cycle('wake_with_restore'))
        if results[1]['timings'].get('prompt_n',10**9)>=results[0]['timings'].get('prompt_n',0)/2:raise RuntimeError('Slot file restored but effective prompt reuse was not established')
        print('IDLE_GPU_EVIDENCE '+json.dumps({'idle_elapsed_seconds':idle_elapsed,'asleep_gpu':asleep_gpu,'page_cache_after_unload':page_cache,'optional_checks_woke_model':False,'results':results}),flush=True);return
    print('IDLE_GPU_EVIDENCE '+json.dumps({'results':results}),flush=True)
if __name__=='__main__':main()
