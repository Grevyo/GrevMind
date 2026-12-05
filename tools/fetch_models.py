"""Download candidate models at pinned revisions, verify SHA256, write .verified.json.
Usage: python3 fetch_models.py coders|chat
"""
import hashlib,json,pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from download_ranges import download

DEST=pathlib.Path('/media/SSD-SanDisk/GrevMind/models/gguf')
SETS={
 'coders':[
  ('qwen3-coder-next','unsloth/Qwen3-Coder-Next-GGUF','ce09c67b53bc8739eef83fe67b2f5d293c270632',[
    ('UD-Q6_K_XL/Qwen3-Coder-Next-UD-Q6_K_XL-00001-of-00003.gguf',5936288,'68f03d9c0cc72c3359ed94e2058230a1ff484e6403b842e5db499c12f9157fd6'),
    ('UD-Q6_K_XL/Qwen3-Coder-Next-UD-Q6_K_XL-00002-of-00003.gguf',49957125920,'85d82f8962b6b86e0bc61545c163202e463dc0aa51470cda761ef03462c5397f'),
    ('UD-Q6_K_XL/Qwen3-Coder-Next-UD-Q6_K_XL-00003-of-00003.gguf',23155707296,'439931934d3d3f64d95daabec1fefe59e94ed7e0561f090053f01bd29b0847a4')]),
  ('gpt-oss-120b','unsloth/gpt-oss-120b-GGUF','ff1a82da6ad466e32284fa3d2b86694db3204789',[
    ('gpt-oss-120b-F16.gguf',65369017728,'2d1f0298ae4b6c874d5a468598c5ce17c1763b3fea99de10b1a07df93cef014f')])],
 'chat':[
  ('gemma4-26b-qat','google/gemma-4-26B-A4B-it-qat-q4_0-gguf','d1c082be9cf3c8a514acf63b8761f4b41935842e',[
    ('gemma-4-26B_q4_0-it.gguf',14400000000,'3eca3b8f6d7baf218a7dd6bba5fb59a56ee25fe2d567b6f5f589b4f697eca51d')]),
  ('gemma4-26b-uncensored-balanced','HauhauCS/Gemma4-26B-A4B-Uncensored-HauhauCS-Balanced','96c11c22b1128c3c8c655b21557b409f307c557f',[
    ('Gemma4-26B-A4B-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf',None,'f8b1da6dc139e6928159e536bc85602adbc1412018871732a878dedcad7ccafd')])],
}

def sha256(path):
    digest=hashlib.sha256()
    with open(path,'rb') as handle:
        for block in iter(lambda:handle.read(16*1024*1024),b''):digest.update(block)
    return digest.hexdigest()

def size_of(repo,revision,name):
    import urllib.request
    with urllib.request.urlopen('https://huggingface.co/api/models/'+repo+'/tree/'+revision+'?recursive=true',timeout=60) as response:
        return next(item['size'] for item in json.load(response) if item['path']==name)

def fetch(entries):
    for model,repo,revision,files in entries:
        for name,size,expected in files:
            path=DEST/pathlib.Path(name).name;marker=path.with_suffix('.verified.json')
            if marker.exists():print('Already verified: '+path.name,flush=True);continue
            size=size_of(repo,revision,name)
            print('Downloading '+path.name,flush=True)
            download('https://huggingface.co/'+repo+'/resolve/'+revision+'/'+name,path,size)
            actual=sha256(path)
            if actual!=expected:raise SystemExit('SHA256 mismatch for '+path.name)
            path.with_suffix('.ranges.json').unlink(missing_ok=True)
            marker.write_text(json.dumps({'sha256':actual,'bytes':size,'id':model,'repo':repo,'revision':revision,'file':name},indent=2))
            print('Verified '+path.name,flush=True)
    print('All requested models downloaded and verified',flush=True)

if __name__=='__main__':fetch(SETS[sys.argv[1]])
