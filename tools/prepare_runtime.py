"""Fetch one pinned upstream CUDA 12.8 build into GrevMind's SSD directory."""
import hashlib,io,json,lzma,os,pathlib,subprocess,tarfile,urllib.request

ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind')
TAG='b11905'
ASSETS={
 'llama-b11905-bin-ubuntu-cuda-12.8-x64.tar.gz':'7e5b5cadbb1ca603cfe34ab2d863837339c965b72c6201149f75b1acd3fcc80c',
 'cudart-llama-b11905-bin-ubuntu-cuda-12.8-x64.tar.gz':'35275ef7a2836e18a7a3c38eaf404ae20a61eb7ff75fec0b1f0cd8bbf9517146',
}

def libgomp(dest):
 marker=dest/'libgomp-package.json'
 if marker.exists():return
 print('Resolving missing OpenMP library from Debian package metadata; no OS installation',flush=True)
 with urllib.request.urlopen('https://deb.debian.org/debian/dists/bookworm/main/binary-amd64/Packages.xz',timeout=90) as r:
  records=lzma.decompress(r.read()).decode().split('\n\n')
 record=next(x for x in records if x.startswith('Package: libgomp1\n'))
 fields=dict(line.split(': ',1) for line in record.splitlines() if ': ' in line and not line.startswith(' '))
 url='https://deb.debian.org/debian/'+fields['Filename']
 with urllib.request.urlopen(url,timeout=60) as r:data=r.read()
 if hashlib.sha256(data).hexdigest()!=fields['SHA256']:raise RuntimeError('OpenMP package integrity failed')
 if not data.startswith(b'!<arch>\n'):raise RuntimeError('Invalid Debian archive')
 offset=8
 while offset<len(data):
  header=data[offset:offset+60];name=header[:16].decode().strip().rstrip('/');size=int(header[48:58]);offset+=60
  block=data[offset:offset+size];offset+=size+size%2
  if name.startswith('data.tar'):
   with tarfile.open(fileobj=io.BytesIO(block)) as archive:archive.extractall(dest/'system-libs',filter='data')
 marker.write_text(json.dumps({'url':url,'sha256':fields['SHA256'],'version':fields['Version']},indent=2))

def main():
 if not os.path.ismount(ROOT.parent):raise SystemExit('SSD must be mounted')
 os.umask(0o077)
 dest=ROOT/'runtime'/TAG; dest.mkdir(parents=True,exist_ok=True)
 for name,expected in ASSETS.items():
  target=dest/name
  if not target.exists():
   tmp=target.with_suffix('.partial');print('Downloading pinned runtime:',name,flush=True)
   with urllib.request.urlopen('https://github.com/ggml-org/llama.cpp/releases/download/'+TAG+'/'+name,timeout=90) as response,tmp.open('wb') as out:
    while block:=response.read(4*1024*1024):out.write(block)
   tmp.replace(target)
  digest=hashlib.file_digest(target.open('rb'),'sha256').hexdigest()
  if digest!=expected:raise SystemExit('SHA256 mismatch: '+name)
  with tarfile.open(target) as archive:archive.extractall(dest,filter='data')
  print('Verified and extracted:',name,flush=True)
 servers=list(dest.rglob('llama-server'))
 if len(servers)!=1:raise SystemExit('Expected exactly one llama-server')
 libgomp(dest)
 server=servers[0]; libraries=sorted({str(p.parent) for p in dest.rglob('*.so*')})
 env=dict(os.environ,LD_LIBRARY_PATH=':'.join(libraries),CUDA_VISIBLE_DEVICES='GPU-1068090e-eccc-46cb-3923-4a81804be3b9')
 manifest={'tag':TAG,'server':str(server),'library_path':env['LD_LIBRARY_PATH'],'assets':ASSETS}
 (dest/'manifest.json').write_text(json.dumps(manifest,indent=2))
 result=subprocess.run([str(server),'--list-devices'],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45)
 print(result.stdout,flush=True)
 if result.returncode:raise SystemExit(result.returncode)
 print('Runtime probe finished. No service or model was changed.',flush=True)

if __name__=='__main__':main()
