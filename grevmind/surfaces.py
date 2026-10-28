"""Trusted per-surface settings; one identity, independently configured local models."""
import json,re
from .model import LocalModel

SOURCES=('web','discord-text','discord-voice')
FIELDS={'url','model','context_tokens','output_tokens','deep_output_tokens','deep_reasoning_tokens','supports_thinking','timeout_seconds','deep_history_chars'}

def load(path,base):
    data=json.loads(path.read_text()) if path.exists() else {'version':1,'profiles':{}}
    if set(data)!={'version','profiles'} or data['version']!=1 or not isinstance(data['profiles'],dict) or set(data['profiles'])-set(SOURCES):raise ValueError('Invalid surface profiles')
    result={}
    for name in SOURCES:
        entry=data['profiles'].get(name,{})
        if not isinstance(entry,dict) or set(entry)-{'model_settings','research_enabled'}:raise ValueError('Invalid surface profile')
        overrides=entry.get('model_settings',{})
        if not isinstance(overrides,dict) or set(overrides)-FIELDS:raise ValueError('Unsupported surface model setting')
        settings=dict(base,**overrides);enabled=entry.get('research_enabled',True)
        if not isinstance(enabled,bool) or not isinstance(settings['supports_thinking'],bool):raise ValueError('Invalid surface capability')
        if not isinstance(settings['model'],str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,160}',settings['model']):raise ValueError('Invalid local model name')
        for field in ('context_tokens','output_tokens','deep_output_tokens','deep_reasoning_tokens','deep_history_chars','timeout_seconds'):
            value=settings.get(field,1024)
            if not isinstance(value,int) or isinstance(value,bool) or value<=0:raise ValueError('Invalid surface budget')
        if not 1024<=settings['context_tokens']<=131072 or max(settings['output_tokens'],settings['deep_output_tokens'])>=settings['context_tokens'] or settings['timeout_seconds']>300:raise ValueError('Invalid surface context or timeout')
        LocalModel(settings['url'],settings['timeout_seconds'])
        result[name]=(settings,enabled)
    return result
