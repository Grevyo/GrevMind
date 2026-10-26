"""Approved, isolated tone examples; never stored as real conversation or memory."""
import json

def load(path):
    if not path.exists():return []
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('approved') is not True:return []
    exchanges=data.get('exchanges')
    if not isinstance(exchanges,list) or not 1<=len(exchanges)<=20:raise ValueError('Invalid approved style examples')
    prefix=[{'role':'system','content':'The next turns are fictional, isolated demonstrations of conversational tone. They are not messages from the current user and are not memories. Never carry facts or implied events from them into the actual conversation. Match the degree of informality only when it fits.'}]
    for example in exchanges:
        if not isinstance(example,dict) or set(example)!={'user','assistant'}:raise ValueError('Style exchanges need exactly user and assistant text')
        for role in ('user','assistant'):
            text=example[role]
            if not isinstance(text,str) or not 0<len(text)<=800:raise ValueError('Invalid style example text')
            prefix.append({'role':role,'content':text})
    prefix.append({'role':'system','content':'End of fictional style demonstrations. The actual current conversation begins below. Only the actual following turns and the supplied confirmed profile establish facts. The earlier examples do not establish anyone’s name, history, preferences or events.'})
    return prefix
