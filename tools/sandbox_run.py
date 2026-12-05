"""Run untrusted Python with no network, a hidden filesystem and hard resource limits.

No root needed: a fresh user + network + mount namespace, tmpfs over every writable or
private tree, and rlimits on CPU, memory, file size and open files. The program is read
from stdin so nothing on disk is handed to it.
Usage: run(code, seconds) -> (exit_code, stdout, stderr)
"""
import ctypes,os,resource,signal,subprocess

HIDDEN=['/media','/DATA','/home','/root','/mnt','/tmp','/var','/run','/srv','/opt','/etc/ssh']
MS_REC,MS_PRIVATE,MS_NOSUID,MS_NODEV=16384,1<<18,2,4

def _isolate():
    uid,gid=os.getuid(),os.getgid()
    os.unshare(os.CLONE_NEWUSER|os.CLONE_NEWNET|os.CLONE_NEWNS)
    with open('/proc/self/setgroups','w') as f:f.write('deny')
    with open('/proc/self/uid_map','w') as f:f.write('0 %d 1'%uid)
    with open('/proc/self/gid_map','w') as f:f.write('0 %d 1'%gid)
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.mount(None,b'/',None,MS_REC|MS_PRIVATE,None)!=0:raise OSError(ctypes.get_errno(),'make mounts private')
    for path in HIDDEN:
        if os.path.isdir(path) and libc.mount(b'tmpfs',path.encode(),b'tmpfs',MS_NOSUID|MS_NODEV,b'size=64m,mode=1777')!=0:
            raise OSError(ctypes.get_errno(),'hide '+path)
    os.chdir('/tmp');os.setsid()
    for limit,value in ((resource.RLIMIT_CPU,20),(resource.RLIMIT_AS,2<<30),(resource.RLIMIT_FSIZE,16<<20),
                        (resource.RLIMIT_NOFILE,64),(resource.RLIMIT_CORE,0)):
        resource.setrlimit(limit,(value,value))

def run(code,seconds=15):
    process=subprocess.Popen(['/usr/bin/python3','-I','-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
      preexec_fn=_isolate,env={'PATH':'/usr/bin','HOME':'/tmp','PYTHONHASHSEED':'0'},text=True)
    try:out,err=process.communicate(code,timeout=seconds)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid,signal.SIGKILL);out,err=process.communicate();return 'timeout',out[-4000:],err[-4000:]
    return process.returncode,out[-4000:],err[-4000:]

if __name__=='__main__':
    probe='''
import os,socket,urllib.request
print('home hidden', os.listdir('/media')==[] and os.listdir('/home')==[])
try: urllib.request.urlopen('http://1.1.1.1',timeout=3); print('NETWORK OPEN')
except Exception as e: print('network blocked', type(e).__name__)
try: open('/usr/bin/x','w'); print('SYSTEM WRITABLE')
except OSError as e: print('system read-only', e.errno)
'''
    print(run(probe))
