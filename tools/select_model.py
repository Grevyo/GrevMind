"""Select a measured candidate only after reviewing its actual conversation."""
import argparse,json,pathlib,statistics

ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind')

def main():
 p=argparse.ArgumentParser();p.add_argument('candidate');p.add_argument('--quality-reviewed',action='store_true');p.add_argument('--max-warm-first-seconds',type=float,default=2.0);args=p.parse_args()
 if not 0<args.max_warm_first_seconds<=30:raise SystemExit('Invalid accepted latency target')
 source=pathlib.Path(__file__).resolve().parents[1]
 candidate=next(c for c in json.loads((source/'config/candidates.json').read_text()) if c['id']==args.candidate)
 report=json.loads((ROOT/'logs'/('moe-'+args.candidate+'.json')).read_text())
 if len(report['turns'])<5:raise SystemExit('STOP: incomplete conversation replay')
 speeds=[]
 for turn in report['turns']:
  timings=turn.get('timings',{})
  rate=timings.get('predicted_per_second')
  if not rate:
   tokens=turn.get('usage',{}).get('completion_tokens',0)
   generation=turn['total_seconds']-turn['first_content_seconds']
   if generation>0 and tokens>1:rate=(tokens-1)/generation
  if rate:speeds.append(rate)
 if len(speeds)<5:raise SystemExit('STOP: missing generation timing evidence')
 warm_first=[turn['first_content_seconds'] for turn in report['turns'][1:]]
 metrics={'median_tokens_per_second':statistics.median(speeds),'worst_warm_first_content_seconds':max(warm_first)}
 print(json.dumps(metrics),flush=True)
 if metrics['median_tokens_per_second']<8 or max(warm_first)>args.max_warm_first_seconds:
  raise SystemExit('STOP: candidate did not meet the requested speed/latency targets')
 if not candidate['thinking']:raise SystemExit('STOP: this baseline cannot supply the requested same-model thinking mode')
 if not args.quality_reviewed:raise SystemExit('STOP: review actual replies before selecting a model')
 settings=json.loads((source/'config/chat.json').read_text());settings.update(model=candidate['id'],supports_thinking=candidate['thinking'],url='http://llama:8080')
 (source/'config/chat.json').write_text(json.dumps(settings,indent=2)+'\n')
 (source/'config/selection.json').write_text(json.dumps({**candidate,'metrics':metrics,'accepted_warm_first_content_seconds':args.max_warm_first_seconds,'quality_reviewed':True},indent=2)+'\n')
 print('Candidate selected in source configuration. No live service changed.',flush=True)

if __name__=='__main__':main()
