"""Measure STT on supplied recordings and compare British Kokoro CPU voices.

This is an optional benchmark, not an always-on recording service.
"""
import argparse,json,os,pathlib,re,resource,subprocess,sys,time,urllib.request

ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind')
os.environ['HF_HOME']=str(ROOT/'models/speech/huggingface')
os.environ['XDG_CACHE_HOME']=str(ROOT/'models/speech/cache')

def words(text):return re.findall(r"[a-z0-9']+",text.lower())
def errors(expected,actual):
 a,b=words(expected),words(actual);previous=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  row=[i]
  for j,y in enumerate(b,1):row.append(min(row[-1]+1,previous[j]+1,previous[j-1]+(x!=y)))
  previous=row
 return previous[-1],len(a)

def stt(manifest,names=('small.en','medium.en','distil-large-v3'),threads=2):
 from faster_whisper import WhisperModel
 import ctranslate2
 os.environ['HF_HOME']=str(ROOT/'models/speech/huggingface')
 try:
  types=ctranslate2.get_supported_compute_types('cuda',0)
  if not types:raise RuntimeError('No supported GPU compute type')
  device='cuda';compute='int8_float32' if 'int8_float32' in types else 'float32'
  probe={'supported_compute_types':sorted(types),'chosen':compute}
 except Exception as error:device='cpu';compute='int8';probe={'gpu_probe_failed':type(error).__name__}
 report={'speech_source':json.loads(pathlib.Path(manifest).read_text()),'models':[],'gpu_probe':probe}
 samples=report['speech_source']['samples']
 for name in names:
  start=time.monotonic()
  try:model=WhisperModel(name,device=device,compute_type=compute,cpu_threads=threads,num_workers=1,download_root=str(ROOT/'models/speech/whisper'))
  except Exception as error:
   if device=='cpu':raise
   print(json.dumps({'model':name,'gpu_load_failed':type(error).__name__,'fallback':'cpu int8'}),flush=True)
   device='cpu';compute='int8';model=WhisperModel(name,device=device,compute_type=compute,cpu_threads=threads,num_workers=1,download_root=str(ROOT/'models/speech/whisper'))
  loaded=time.monotonic()-start;results=[]
  warm=time.monotonic();segments,_=model.transcribe(samples[0]['path'],language='en',vad_filter=True,beam_size=1,condition_on_previous_text=False)
  try:list(segments)
  except Exception as error:
   if device=='cpu':raise
   print(json.dumps({'model':name,'gpu_warmup_failed':type(error).__name__,'fallback':'cpu int8'}),flush=True)
   del model;device='cpu';compute='int8';model=WhisperModel(name,device=device,compute_type=compute,cpu_threads=threads,num_workers=1,download_root=str(ROOT/'models/speech/whisper'))
   segments,_=model.transcribe(samples[0]['path'],language='en',vad_filter=True,beam_size=1,condition_on_previous_text=False);list(segments)
  warmup=time.monotonic()-warm
  for sample in samples:
   start=time.monotonic();segments,info=model.transcribe(sample['path'],language='en',vad_filter=True,beam_size=1,condition_on_previous_text=False)
   try:text=' '.join(segment.text.strip() for segment in segments)
   except Exception as error:
    if device=='cpu':raise
    print(json.dumps({'model':name,'gpu_inference_failed':type(error).__name__,'fallback':'cpu int8'}),flush=True)
    del model;device='cpu';compute='int8';model=WhisperModel(name,device=device,compute_type=compute,cpu_threads=threads,num_workers=1,download_root=str(ROOT/'models/speech/whisper'))
    start=time.monotonic();segments,info=model.transcribe(sample['path'],language='en',vad_filter=True,beam_size=1,condition_on_previous_text=False)
    text=' '.join(segment.text.strip() for segment in segments)
   elapsed=time.monotonic()-start
   wrong,total=errors(sample['text'],text)
   result={'speaker':sample['speaker'],'reference':sample['text'],'transcription':text,'seconds':elapsed,'word_errors':wrong,'reference_words':total,'audio_seconds':info.duration}
   print(json.dumps({'model':name,**result}),flush=True);results.append(result)
  gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used','--format=csv,noheader'],text=True).strip()
  report['models'].append({'name':name,'device':device,'compute_type':compute,'threads':threads,'load_seconds_including_download':loaded,
   'cold_warmup_seconds':warmup,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'gpu_memory':gpu,'samples':results})
  (ROOT/('logs/stt-'+name+'.json')).write_text(json.dumps(report,indent=2))
  del model
 return report

def tts():
 import numpy as np,soundfile as sf
 from kokoro_onnx import Kokoro
 import onnxruntime as ort
 os.environ['HF_HOME']=str(ROOT/'models/speech/huggingface')
 dest=ROOT/'models/speech/kokoro';dest.mkdir(parents=True,exist_ok=True)
 lock=dest/'release.json'
 if not lock.exists():
  with urllib.request.urlopen('https://api.github.com/repos/thewh1teagle/kokoro-onnx/releases/tags/model-files-v1.0',timeout=30) as response:release=json.load(response)
  selected=[]
  for name in ('kokoro-v1.0.onnx','voices-v1.0.bin'):
   asset=next(a for a in release['assets'] if a['name']==name)
   selected.append({'name':name,'asset_id':asset['id'],'bytes':asset['size'],'url':asset['browser_download_url'],
     'sha256':(asset.get('digest') or '').removeprefix('sha256:'),
     'digest_source':'publisher' if asset.get('digest') else 'first official TLS download; publisher provides no digest'})
  lock.write_text(json.dumps(selected,indent=2))
 import hashlib
 assets=json.loads(lock.read_text())
 for item in assets:
  target=dest/item['name']
  if not target.exists():
   partial=target.with_suffix(target.suffix+'.partial')
   with urllib.request.urlopen(item['url'],timeout=120) as response,partial.open('wb') as output:
    while block:=response.read(1024*1024):output.write(block)
   if partial.stat().st_size!=item['bytes']:raise RuntimeError('Incomplete TTS asset download')
   partial.replace(target)
  if target.stat().st_size!=item['bytes']:raise RuntimeError('TTS asset size mismatch')
  with target.open('rb') as handle:digest=hashlib.file_digest(handle,'sha256').hexdigest()
  if item['sha256'] and digest!=item['sha256']:raise RuntimeError('TTS asset integrity check failed')
  if not item['sha256']:item['sha256']=digest;lock.write_text(json.dumps(assets,indent=2))
 session_options=ort.SessionOptions();session_options.intra_op_num_threads=2;session_options.inter_op_num_threads=1
 session=ort.InferenceSession(str(dest/'kokoro-v1.0.onnx'),sess_options=session_options,providers=['CPUExecutionProvider'])
 model=Kokoro.from_session(session,str(dest/'voices-v1.0.bin'))
 output=ROOT/'research/voice-samples';output.mkdir(parents=True,exist_ok=True)
 text="Alright, Grev. Three hours fixing a dripping tap? Fair play, at least the kitchen's still standing. What are we sorting out next?"
 report=[]
 for voice in ('bm_george','bm_lewis','bf_emma'):
  start=time.monotonic();audio,rate=model.create(text,voice=voice,speed=1.0,lang='en-gb');elapsed=time.monotonic()-start
  path=output/(voice+'.wav');sf.write(path,audio,rate)
  row={'voice':voice,'text':text,'generation_seconds':elapsed,'audio_seconds':len(audio)/rate,'real_time_factor':elapsed/(len(audio)/rate),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'path':str(path)}
  report.append(row);print(json.dumps(row),flush=True)
 (ROOT/'logs/tts-kokoro-benchmark.json').write_text(json.dumps(report,indent=2))
 return report

def main():
 p=argparse.ArgumentParser();p.add_argument('--stt-manifest');p.add_argument('--stt-single',choices=('small.en','medium.en','distil-large-v3'));p.add_argument('--threads',type=int,default=2);p.add_argument('--tts',action='store_true');args=p.parse_args()
 if not os.path.ismount(ROOT.parent):raise SystemExit('SSD missing')
 os.umask(0o077);(ROOT/'logs').mkdir(exist_ok=True)
 if args.stt_manifest:
  if args.stt_single:stt(args.stt_manifest,(args.stt_single,),args.threads)
  else:
   report={'speech_source':json.loads(pathlib.Path(args.stt_manifest).read_text()),'models':[]}
   for name in ('small.en','medium.en','distil-large-v3'):
    subprocess.run([sys.executable,__file__,'--stt-manifest',args.stt_manifest,'--stt-single',name,'--threads',str(args.threads)],check=True)
    report['models'].extend(json.loads((ROOT/('logs/stt-'+name+'.json')).read_text())['models'])
    (ROOT/'logs/stt-benchmark.json').write_text(json.dumps(report,indent=2))
 if args.tts:tts()

if __name__=='__main__':main()
