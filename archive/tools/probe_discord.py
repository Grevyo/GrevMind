"""Exercise real local main-model routing without logging in to Discord or posting."""
import asyncio,json,pathlib,tempfile,time,types
import aiohttp,discord,discord_bot as bot
class Typing:
    async def __aenter__(self):return self
    async def __aexit__(self,*args):pass
async def main():
    with tempfile.TemporaryDirectory() as folder:
        bot.STATE=pathlib.Path(folder)
        client=bot.GrevMind(intents=bot.intents)
        output=[]
        async def capture(message,text):output.append(text)
        client.send_reply=capture
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as session:
            client.http_models=session
            for text,wanted in [('Hello, how are you?','fast'),('Write a Python function that adds two numbers.','coding')]:
                message=types.SimpleNamespace(author=types.SimpleNamespace(id=123,display_name='Setup tester'),content=text,clean_content=text,mentions=[],channel=types.SimpleNamespace(typing=Typing))
                started=time.monotonic();route,context=await client.first_reply(message)
                if route!=wanted:raise RuntimeError('Main model routing probe failed: expected '+wanted+', received '+str(route))
                if not output:raise RuntimeError('No personal main reply produced')
                print(json.dumps({'route':route,'personal_reply_seconds':round(time.monotonic()-started,2),'discord_messages_sent':0}),flush=True)
        # This client was never logged in and holds no Discord HTTP session.
asyncio.run(main())

