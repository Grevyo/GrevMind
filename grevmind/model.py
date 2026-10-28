"""Streaming client for a private llama.cpp server. Never calls an external AI."""
import json,time,urllib.request,urllib.parse

class LocalModel:
    def __init__(self,url,timeout=120):
        parsed=urllib.parse.urlparse(url)
        if parsed.scheme!='http' or parsed.hostname not in ('127.0.0.1','localhost','llama','host.docker.internal'):
            raise ValueError('Use the configured local llama.cpp service')
        self.url=url.rstrip('/');self.timeout=timeout

    def post(self,path,payload):
        headers={'Content-Type':'application/json'}
        if getattr(self,'lease',None):headers['X-GrevMind-Lease']=self.lease
        request=urllib.request.Request(self.url+path,data=json.dumps(payload).encode(),headers=headers)
        return urllib.request.urlopen(request,timeout=self.timeout)

    def tokens(self,messages,tools=None):
        payload={'messages':messages,'add_generation_prompt':True}
        if tools:payload['tools']=tools
        with self.post('/apply-template',payload) as response:
            prompt=json.load(response)['prompt']
        with self.post('/tokenize',{'content':prompt,'add_special':False}) as response:
            return len(json.load(response)['tokens'])

    def native(self,messages,settings,tools,choice='auto',usage=None,deep=False):
        """Native function-call deltas, never interpreted from ordinary model prose."""
        payload={'model':settings['model'],'messages':messages,'tools':tools,'tool_choice':choice,
          'parallel_tool_calls':False,'stream':True,'stream_options':{'include_usage':True},'cache_prompt':True,
          'temperature':settings['temperature'],'top_p':settings['top_p'],'min_p':settings['min_p'],
          'repeat_penalty':settings['repeat_penalty'],'max_tokens':settings['deep_output_tokens'] if deep else settings['output_tokens'],
          'chat_template_kwargs':{'enable_thinking':bool(deep)}}
        if deep:payload['reasoning_budget_tokens']=settings.get('deep_reasoning_tokens',1024)
        calls={};finished=None
        with self.post('/v1/chat/completions',payload) as response:
            for line in response:
                if not line.startswith(b'data:'):continue
                raw=line[5:].strip()
                if raw==b'[DONE]':
                    if finished not in ('stop','tool_calls'):raise RuntimeError('Incomplete native model turn')
                    for index,call in sorted(calls.items()):
                        if not call['id'] or not call['function']['name']:raise RuntimeError('Incomplete native function call')
                        yield {'kind':'call','call':call}
                    return
                event=json.loads(raw)
                if event.get('error'):raise RuntimeError('Native model error')
                if usage is not None and event.get('usage'):usage.update(event['usage'])
                for item in event.get('choices',[]):
                    if item.get('finish_reason'):finished=item['finish_reason']
                    delta=item.get('delta',{})
                    if delta.get('content'):yield {'kind':'content','text':delta['content']}
                    for fragment in delta.get('tool_calls',[]):
                        index=fragment.get('index',0)
                        if not isinstance(index,int) or not 0<=index<4:raise RuntimeError('Native tool-call limit')
                        call=calls.setdefault(index,{'id':'','type':'function','function':{'name':'','arguments':''}})
                        call['id']+=fragment.get('id','')
                        function=fragment.get('function',{})
                        for key in ('name','arguments'):call['function'][key]+=function.get(key,'')
                        if len(call['id'])>200 or len(call['function']['name'])>80 or len(call['function']['arguments'])>4096:raise RuntimeError('Native function call exceeds limits')
        raise RuntimeError('Native model stream ended without completion')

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
