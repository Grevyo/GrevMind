"""Bounded text-only parser worker. Input is bytes, never model-generated code."""
import json,resource,sys
resource.setrlimit(resource.RLIMIT_CPU,(3,3))
resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024))
from trafilatura import extract
from .metadata import read_metadata
raw=sys.stdin.buffer.read(1_000_001)
if len(raw)>1_000_000:raise SystemExit('Input limit')
metadata=read_metadata(raw)
text='' if metadata.get('access_restricted') else extract(raw,url=sys.argv[1],include_comments=False,include_tables=False,fast=True) or ''
print(json.dumps({'text':text[:2501],**metadata}))
