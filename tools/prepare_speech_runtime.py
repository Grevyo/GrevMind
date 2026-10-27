"""Create an SSD-local Python speech environment, never install host packages."""
import argparse,hashlib,json,os,pathlib,subprocess,tarfile,urllib.request

ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind')

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--f5',action='store_true');parser.add_argument('--gpu-probe',action='store_true');args=parser.parse_args()
 if args.f5 and args.gpu_probe:raise SystemExit('Choose one benchmark environment')
 if not os.path.ismount(ROOT.parent):raise SystemExit('SSD missing')
 os.umask(0o077);dest=ROOT/'runtime/uv';dest.mkdir(parents=True,exist_ok=True)
 lock=dest/'release.json'
 if not lock.exists():
  with urllib.request.urlopen('https://api.github.com/repos/astral-sh/uv/releases/latest',timeout=30) as r:release=json.load(r)
  asset=next(a for a in release['assets'] if a['name']=='uv-x86_64-unknown-linux-gnu.tar.gz')
  if not asset.get('digest','').startswith('sha256:'):raise RuntimeError('Upstream digest missing')
  lock.write_text(json.dumps({'tag':release['tag_name'],'url':asset['browser_download_url'],'sha256':asset['digest'].split(':',1)[1]},indent=2))
 info=json.loads(lock.read_text());archive=dest/'uv.tar.gz'
 if not archive.exists():
  with urllib.request.urlopen(info['url'],timeout=90) as response,archive.open('wb') as output:
   while block:=response.read(1024*1024):output.write(block)
 with archive.open('rb') as handle:
  if hashlib.file_digest(handle,'sha256').hexdigest()!=info['sha256']:raise RuntimeError('uv checksum mismatch')
 with tarfile.open(archive) as package:package.extractall(dest,filter='data')
 uv=next(dest.rglob('uv'));env=dict(os.environ,UV_PYTHON_INSTALL_DIR=str(ROOT/'runtime/python'),UV_CACHE_DIR=str(ROOT/'runtime/uv-cache'))
 venv=ROOT/('runtime/f5-venv' if args.f5 else 'runtime/speech-venv')
 if not venv.exists():subprocess.run([str(uv),'venv','--python','3.12',str(venv)],check=True,env=env)
 requirements=pathlib.Path(__file__).resolve().parents[1]/('requirements-f5.txt' if args.f5 else 'requirements-speech-gpu.txt' if args.gpu_probe else 'requirements-speech.txt')
 command=[str(uv),'pip','install','--python',str(venv/'bin/python'),'-r',str(requirements)]
 if args.f5:command+=['--extra-index-url','https://download.pytorch.org/whl/cpu','--index-strategy','unsafe-best-match']
 subprocess.run(command,check=True,env=env)
 if args.f5:
  subprocess.run([str(uv),'pip','install','--python',str(venv/'bin/python'),'--no-deps','f5-tts==1.1.22'],check=True,env=env)
 print('Speech environment prepared on SSD. No speech service started.',flush=True)

if __name__=='__main__':main()
