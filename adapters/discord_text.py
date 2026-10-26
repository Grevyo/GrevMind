"""Thin text adapter: public transcripts and participation; generation only via shared core."""
import asyncio,json,os,pathlib,time,urllib.request
import discord
from grevmind.participation import Participation
from grevmind.public_history import PublicHistory

class Bot(discord.Client):
    async def setup_hook(self):
        self.config=json.loads(pathlib.Path(os.environ['DISCORD_CONFIG']).read_text())
        self.history=PublicHistory(pathlib.Path(os.environ.get('PUBLIC_STATE','/public'))/'conversation.sqlite')
        self.participation=Participation();self.lock=asyncio.Lock();self.last_error=None
    async def on_ready(self):
        if str(self.user.id)!=self.config['application_id']:await self.close();return
        print('Discord connected; all generation uses the shared GrevMind core.',flush=True)
    def call_core(self,messages):
        payload={'model':'grevmind','stream':False,'messages':messages}
        request=urllib.request.Request(os.environ['CORE_URL']+'/v1/chat/completions',data=json.dumps(payload).encode(),
          headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ['DISCORD_API_KEY']})
        with urllib.request.urlopen(request,timeout=180) as response:
            return json.load(response)['choices'][0]['message']['content']
    async def on_message(self,message):
        if not(message.guild and str(message.guild.id)==self.config['guild_id'] and str(message.channel.id)==self.config['channel_id']):return
        if message.author.bot or message.webhook_id or not message.content.strip():return
        server=str(message.guild.id);author=str(message.author.id)
        reference=getattr(message.reference,'resolved',None) if message.reference else None
        reply_to_bot=getattr(getattr(reference,'author',None),'id',None)==self.user.id
        mentioned=any(user.id==self.user.id for user in message.mentions)
        mode=self.participation.decide(server,author,message.clean_content,mentioned,reply_to_bot,
          bool(message.reference and not reply_to_bot),bool(message.mentions) and not mentioned)
        self.participation.observed(server,author)
        self.history.record(message.id,server,'user',message.author.display_name,message.clean_content)
        if mode not in ('direct','consider'):return
        # Capture the exact previous turns before any later message arrives.
        messages=self.history.turns(server)
        async with self.lock:
            try:
                async with message.channel.typing():answer=await asyncio.to_thread(self.call_core,messages)
                display=answer.replace('<!-- grevmind:meta -->','').replace('<!-- /grevmind:meta -->','')
                for offset in range(0,len(display),1900):
                    await message.reply(display[offset:offset+1900],mention_author=False,allowed_mentions=discord.AllowedMentions.none())
                self.history.record('reply-'+str(message.id),server,'assistant','GrevMind',answer)
                self.participation.spoke(server,author);self.last_error=None
            except Exception as error:
                self.last_error=type(error).__name__
                await message.reply('The local model connection failed; I haven’t completed that reply.',mention_author=False,allowed_mentions=discord.AllowedMentions.none())

def main():
    os.umask(0o077)
    intents=discord.Intents.none();intents.guilds=True;intents.guild_messages=True;intents.message_content=True
    config=json.loads(pathlib.Path(os.environ['DISCORD_CONFIG']).read_text())
    Bot(intents=intents,allowed_mentions=discord.AllowedMentions.none()).run(config['token'],log_handler=None)

if __name__=='__main__':main()
