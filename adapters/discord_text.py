"""Thin text adapter: public transcripts and participation; generation only via shared core."""
import asyncio,json,os,pathlib,re,urllib.request
import discord

class Bot(discord.Client):
    async def setup_hook(self):
        self.config=json.loads(pathlib.Path(os.environ['DISCORD_CONFIG']).read_text())
        self.lock=asyncio.Lock();self.last_error=None;self.sent=[]
    async def on_ready(self):
        if str(self.user.id)!=self.config['application_id']:await self.close();return
        print('Discord connected; all generation uses the shared GrevMind core.',flush=True)
    def call_core(self,path,payload):
        request=urllib.request.Request(os.environ['CORE_URL']+path,data=json.dumps(payload).encode(),
          headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ['DISCORD_API_KEY']})
        with urllib.request.urlopen(request,timeout=180) as response:return json.load(response)
    async def on_message(self,message):
        if not(message.guild and str(message.guild.id)==self.config['guild_id'] and str(message.channel.id)==self.config['channel_id']):return
        if message.author.bot or message.webhook_id or not message.content.strip():return
        server=str(message.guild.id);author=str(message.author.id)
        reference=getattr(message.reference,'resolved',None) if message.reference else None
        reply_to_bot=getattr(getattr(reference,'author',None),'id',None)==self.user.id or getattr(message.reference,'message_id',None) in self.sent
        mentioned=any(user.id==self.user.id for user in message.mentions)
        addressed=mentioned or reply_to_bot or bool(re.search(r'\bgrev\s?mind\b|^\s*/(?:fast|deep)\b',message.clean_content,re.I))
        event={'id':str(message.id),'server':server,'channel':str(message.channel.id),'author':author,'speaker':message.author.display_name,
          'text':message.clean_content,'mentioned':mentioned,'reply_to_bot':reply_to_bot,
          'reply_to_person':bool(message.reference and not reply_to_bot),'other_mentions':bool(message.mentions) and not mentioned}
        try:
            decision=await asyncio.to_thread(self.call_core,'/v1/discord/event',event)
            mode=decision['mode']
            if decision.get('duplicate') or mode not in ('direct','consider'):return
            async with self.lock:
                payload={'model':'grevmind','stream':False,'event_id':str(message.id)}
                if mode=='consider':result=await asyncio.to_thread(self.call_core,'/v1/chat/completions',payload)
                else:
                    async with message.channel.typing():result=await asyncio.to_thread(self.call_core,'/v1/chat/completions',payload)
                answer=result['choices'][0]['message']['content']
                if not answer.strip():return
                display=answer.replace('<!-- grevmind:meta -->','').replace('<!-- /grevmind:meta -->','')
                for offset in range(0,len(display),1900):
                    sent=await message.reply(display[offset:offset+1900],mention_author=False,allowed_mentions=discord.AllowedMentions.none())
                    self.sent=(self.sent+[sent.id])[-100:]
                await asyncio.to_thread(self.call_core,'/v1/discord/delivered',{'event_id':str(message.id),'text':answer})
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
