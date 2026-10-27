"""Paced Discord edits; only successfully displayed body text enters history."""
import time

BEGIN='<!-- grevmind:meta -->';END='<!-- /grevmind:meta -->'

class Draft:
    def __init__(self,send,edit,clock=time.monotonic):
        self.send=send;self.edit=edit;self.clock=clock;self.raw='';self.messages=[];self.last_flush=0
    @property
    def body(self):return self.raw.split(BEGIN,1)[0]
    @property
    def delivered_body(self):return self.body[:sum(len(item[1]) for item in self.messages)]
    async def accept(self,text):
        self.raw+=text
        if len(self.body.strip())>=16 and self.clock()-self.last_flush>=1.2:await self.flush()
    async def flush(self,final=False):
        if not self.raw.strip():return
        display=self.body
        if final and BEGIN in self.raw and END in self.raw:
            display+=self.raw.split(BEGIN,1)[1].split(END,1)[0]
        for index,start in enumerate(range(0,len(display),1900)):
            text=display[start:start+1900]
            if index==len(self.messages):
                handle=await self.send(text);self.messages.append([handle,text])
            elif self.messages[index][1]!=text:
                await self.edit(self.messages[index][0],text);self.messages[index][1]=text
        self.last_flush=self.clock()

def next_content(response):
    """Read in a worker thread; return None only for an explicit completed stream."""
    import json
    while True:
        line=response.readline()
        if not line:raise RuntimeError('Incomplete core stream')
        if not line.startswith(b'data:'):continue
        value=line[5:].strip()
        if value==b'[DONE]':return None
        event=json.loads(value)
        if event.get('error'):raise RuntimeError('Core stream error')
        for choice in event.get('choices',[]):
            text=choice.get('delta',{}).get('content')
            if text:return text
