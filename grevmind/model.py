"""Streaming client for a private llama.cpp server. Never calls an external AI."""
import json,time,urllib.request,urllib.parse

class LocalModel:
    def __init__(self,url,timeout=120):
        parsed=urllib.parse.urlparse(url)
        if parsed.scheme!='http' or parsed.hostname not in ('127.0.0.1','localhost','llama','host.docker.internal'):
            raise ValueError('Use the configured local llama.cpp service')
        self.url=url.rstrip('/');self.timeout=timeout

    def post(self,path,payload):
        request=urllib.request.Request(self.url+path,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        return urllib.request.urlopen(request,timeout=self.timeout)

    def tokens(self,messages):
        with self.post('/apply-template',{'messages':messages,'add_generation_prompt':True}) as response:
            prompt=json.load(response)['prompt']
        with self.post('/tokenize',{'content':prompt,'add_special':False}) as response:
            return len(json.load(response)['tokens'])

    def stream(self,messages,settings,deep=False,usage=None):
        payload={'model':settings['model'],'messages':messages,'stream':True,
          'stream_options':{'include_usage':True},'cache_prompt':True,
          'temperature':settings['temperature'],'top_p':settings['top_p'],
          'min_p':settings['min_p'],'repeat_penalty':settings['repeat_penalty'],
          'max_tokens':settings['deep_output_tokens'] if deep else settings['output_tokens'],
          'chat_template_kwargs':{'enable_thinking':bool(deep)}}
        if deep:payload['reasoning_budget_tokens']=settings.get('deep_reasoning_tokens',1024)
        incomplete=False
        with self.post('/v1/chat/completions',payload) as response:
            for line in response:
                if not line.startswith(b'data:'):continue
                value=line[5:].strip()
                if value==b'[DONE]':
                    if incomplete:raise RuntimeError('Local reply exceeded its generation budget')
                    return
                event=json.loads(value)
                if event.get('error'):raise RuntimeError('Local model returned an error')
                if usage is not None and event.get('usage'):usage.update(event['usage'])
                for choice in event.get('choices',[]):
                    if choice.get('finish_reason')=='length':incomplete=True
                    # Reasoning remains internal; user output is the final answer only.
                    text=choice.get('delta',{}).get('content')
                    if text:yield text
        raise RuntimeError('Local model stream ended without completion')
