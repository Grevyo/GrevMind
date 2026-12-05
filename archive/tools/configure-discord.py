#!/usr/bin/env python3
"""Store a bot token locally after checking its identity and target channel."""
import getpass,json,os,pathlib,sys,urllib.request,urllib.error
B=pathlib.Path('/media/SSD-SanDisk/GrevMind')
APP='1564251766491582555';GUILD='671066245692391434';CHANNEL='1564254849824981082'
def main():
    if not os.path.ismount('/media/SSD-SanDisk'):raise SystemExit('STOP: SanDisk is not mounted')
    if not sys.stdin.isatty():raise SystemExit('Use an interactive terminal so the token can be entered invisibly.')
    dest=B/'config/discord-bot.json'
    if dest.exists():raise SystemExit('Configuration already exists; inspect before changing credentials.')
    token=getpass.getpass('Paste GrevMind BOT token (hidden): ').strip()
    print('Received '+str(len(token))+' characters. Token remains hidden.',flush=True)
    if not token:raise SystemExit('Nothing reached the prompt: this is a terminal paste problem. No request sent.')
    if token.startswith('Bot '):token=token[4:].strip()
    if len(token)>=2 and token[0]==token[-1] and token[0] in ('"',"'"):token=token[1:-1]
    if any(c.isspace() for c in token) or not token.isascii():raise SystemExit('Input contains spaces or unexpected characters. No request sent.')
    if len(token)<40:raise SystemExit('Input is too short for the expected bot token. No request sent.')
    def api(path):
        req=urllib.request.Request('https://discord.com/api/v10'+path,headers={'Authorization':'Bot '+token,'User-Agent':'DiscordBot (https://github.com/Grevyo/GrevMind, 0.1)','Accept':'application/json'})
        try:
            with urllib.request.urlopen(req,timeout=25) as r:return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code==401:raise SystemExit('Discord received the credential but rejected it (401). Nothing was saved. Check the current token from Bot > Reset Token; this is not a silent-prompt display issue.') from None
            code=None
            try:
                response=json.loads(e.read(8192));candidate=response.get('code')
                if isinstance(candidate,int):code=candidate
            except (ValueError,AttributeError):pass
            stage='bot identity' if path=='/users/@me' else '#grevmind channel access'
            print('Failed check: '+stage+'; HTTP '+str(e.code)+'; Discord code: '+str(code),flush=True)
            if code==50001:raise SystemExit('The bot is missing access to the target channel. Check the GrevMind role/channel visibility. Nothing saved.') from None
            if code==50013:raise SystemExit('Discord reports missing permissions. Nothing saved.') from None
            if e.code==403 and code is None:raise SystemExit('Discord returned a non-API access block, possibly its edge protection. No token value was logged; nothing saved.') from None
            raise SystemExit('Discord verification failed; no token value was logged and nothing was saved.') from None
        except OSError:raise SystemExit('Could not reach Discord; no credentials saved.') from None
    me=api('/users/@me')
    if not me.get('bot') or me.get('id')!=APP:raise SystemExit('STOP: token does not belong to GrevMind Bot')
    ch=api('/channels/'+CHANNEL)
    if ch.get('guild_id')!=GUILD or ch.get('type')!=0:raise SystemExit('STOP: unexpected server or channel')
    os.umask(0o077)
    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump({'token':token,'application_id':APP,'guild_id':GUILD,'channel_id':CHANNEL},f)
    print('Verified GrevMind bot and #grevmind. Credentials saved privately; no messages sent.')
if __name__=='__main__':main()

