"""Thin text adapter: public transcripts and participation; generation only via shared core."""
import asyncio,json,os,pathlib,re,time,urllib.request
import discord
from .streaming import StagedDraft,next_update

class Bot(discord.Client):
    async def setup_hook(self):
        self.config=json.loads(pathlib.Path(os.environ['DISCORD_CONFIG']).read_text())
        self.lock=asyncio.Lock();self.last_error=None;self.sent=[]
        self.status_task=asyncio.create_task(self.heartbeat())
    async def heartbeat(self):
        path=os.environ.get('STATUS_FILE')
        if not path:return
        while not self.is_closed():
            target=pathlib.Path(path);temporary=target.with_suffix('.tmp')
            temporary.write_text(json.dumps({'ready':self.is_ready(),'at':time.time()}));temporary.replace(target)
            await asyncio.sleep(5)
    async def on_ready(self):
        if str(self.user.id)!=self.config['application_id']:await self.close();return
        print('Discord connected; all generation uses the shared GrevMind core.',flush=True)
    def open_core(self,path,payload):
        request=urllib.request.Request(os.environ['CORE_URL']+path,data=json.dumps(payload).encode(),
          headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ['DISCORD_API_KEY']})
        return urllib.request.urlopen(request,timeout=300)
    def call_core(self,path,payload):
        with self.open_core(path,payload) as response:return json.load(response)
    async def answer(self,message,event_id):
        async def send(text):
            sent=await message.reply(text,mention_author=False,allowed_mentions=discord.AllowedMentions.none())
            self.sent=(self.sent+[sent.id])[-100:];return sent
        async def edit(sent,text):await sent.edit(content=text,allowed_mentions=discord.AllowedMentions.none())
        draft=StagedDraft(send,edit);stored='';response=None
        async def record():
            nonlocal stored
            actual=draft.delivered_body
            if actual and actual!=stored:
                await asyncio.to_thread(self.call_core,'/v1/discord/delivered',{'event_id':event_id,'text':actual})
                stored=actual
        try:
            response=await asyncio.to_thread(self.open_core,'/v1/chat/completions',{'model':'grevmind','stream':True,'event_id':event_id})
            while True:
                update=await asyncio.to_thread(next_update,response)
                if update is None:break
                await draft.accept(update)
                await record()
            await draft.flush(final=True)
        finally:
            if response:response.close()
            await record()
    async def on_message(self,message):
        if not(message.guild and str(message.guild.id)==self.config['guild_id'] and str(message.channel.id)==self.config['channel_id']):return
        if message.author.bot or message.webhook_id or not message.content.strip():return
        server=str(message.guild.id);author=str(message.author.id)
        reference=getattr(message.reference,'resolved',None) if message.reference else None
        if message.reference and not getattr(reference,'author',None) and message.reference.channel_id in (None,message.channel.id):
            try:reference=await message.channel.fetch_message(message.reference.message_id)
            except discord.HTTPException:reference=None
        reply_to_bot=getattr(getattr(reference,'author',None),'id',None)==self.user.id or getattr(message.reference,'message_id',None) in self.sent
        mentioned=any(user.id==self.user.id for user in message.mentions)
        addressed=mentioned or reply_to_bot or bool(re.search(r'\bgrev\s?mind\b|^\s*/(?:fast|deep|search|code)\b',message.clean_content,re.I))
        event={'id':str(message.id),'server':server,'channel':str(message.channel.id),'author':author,'speaker':message.author.display_name,
          'text':message.content,'username':message.author.name,'mentioned':mentioned,'reply_to_bot':reply_to_bot,
          'mentions':[{'id':str(user.id),'username':user.name,'display_name':user.display_name} for user in message.mentions],
          'reply_to_author':str(reference.author.id) if getattr(reference,'author',None) else '',
          'reply_to_message':str(message.reference.message_id) if message.reference else '',
          'reply_to_person':bool(message.reference and not reply_to_bot),'other_mentions':bool(message.mentions) and not mentioned}
        try:
            decision=await asyncio.to_thread(self.call_core,'/v1/discord/event',event)
            mode=decision['mode']
            if decision.get('duplicate') or mode not in ('direct','consider'):return
            async with self.lock:
                if mode=='consider':await self.answer(message,str(message.id))
                else:
                    async with message.channel.typing():await self.answer(message,str(message.id))
                self.last_error=None
        except Exception as error:
            self.last_error=type(error).__name__
            if addressed:
                await message.reply('The local model connection failed; I haven’t completed that reply.',mention_author=False,allowed_mentions=discord.AllowedMentions.none())

def main():
    os.umask(0o077)
    intents=discord.Intents.none();intents.guilds=True;intents.guild_messages=True;intents.message_content=True
    config=json.loads(pathlib.Path(os.environ['DISCORD_CONFIG']).read_text())
    Bot(intents=intents,allowed_mentions=discord.AllowedMentions.none()).run(config['token'],log_handler=None)

if __name__=='__main__':main()
