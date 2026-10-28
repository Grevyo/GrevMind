"""History is content; delivery annotations and private data are not public turns."""
import re

META=re.compile(r'\n*<!-- grevmind:meta -->.*?<!-- /grevmind:meta -->\s*$',re.S)
WEB_META=re.compile(r'\n\n---\n\*Model: [^\n]+ · (?:fast|deep) · [^\n]*\*\s*$')
WAKE=re.compile(r'<!-- grevmind:wake -->.*?<!-- /grevmind:wake -->\s*',re.S)

def clean(text):
    return WAKE.sub('',WEB_META.sub('',META.sub('',text))).rstrip()

def turns(messages,public_identity=False):
    if not isinstance(messages,list) or not messages:raise ValueError('Conversation turns are required')
    result=[]
    for message in messages:
        if not isinstance(message,dict):raise ValueError('Invalid conversation turn')
        role=message.get('role');content=message.get('content')
        if role not in ('user','assistant','system','developer'):raise ValueError('Text conversation roles only')
        # Adapters cannot replace SOUL or inject private provider/system configuration.
        if role in ('system','developer'):continue
        if content is None and role=='assistant':continue
        if isinstance(content,list):
            if any(not isinstance(p,dict) or p.get('type') not in ('text','input_text') or not isinstance(p.get('text'),str) for p in content):raise ValueError('This endpoint accepts text only')
            content='\n'.join(p['text'] for p in content)
        if not isinstance(content,str):raise ValueError('Invalid text content')
        content=clean(content) if role=='assistant' else content
        name=message.get('name')
        if content:
            turn={'role':role,'content':content}
            if name and role=='user':turn['name']=str(name)[:100]
            if public_identity and isinstance(message.get('discord'),dict):turn['discord']=message['discord']
            result.append(turn)
    if not result or result[-1]['role']!='user':raise ValueError('The last turn must be a user message')
    return result

def override(messages):
    latest=messages[-1]['content']
    match=re.match(r'^\s*/(fast|deep)\b\s*',latest,re.I)
    if not match:return None,messages
    updated=[dict(m) for m in messages];updated[-1]['content']=latest[match.end():]
    if not updated[-1]['content'].strip():raise ValueError('Write a message after the route command')
    return match[1].lower(),updated

def footer(model,mode,reason,web=False):
    safe=lambda s:re.sub(r'[\r\n<>]',' ',str(s))[:180]
    if web:return '\n\n---\n*Model: '+safe(model)+' · '+safe(mode)+' · '+safe(reason)+'*'
    return '\n\n<!-- grevmind:meta -->\n— '+safe(model)+' · '+safe(mode)+' · '+safe(reason)+'\n<!-- /grevmind:meta -->'
