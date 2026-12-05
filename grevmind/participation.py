"""Shared participation rules for Discord text and transcribed voice."""
import re,time

def stop_requested(text):
    text=re.sub(r'^\s*@?grev\s?mind[,:]?\s*','',text,flags=re.I)
    return bool(re.search(r'^\s*(?:please\s+)?(?:stop(?: replying| responding| talking)?|be quiet|shut up|leave me alone)\b',text,re.I))

class Participation:
    def __init__(self,clock=time.monotonic,text_cooldown=20,minimum_words=2):
        self.clock=clock;self.last={};self.muted={};self.last_interjection={}
        self.text_cooldown=text_cooldown;self.minimum_words=minimum_words
    def decide(self,server,author,text,mentioned=False,reply_to_bot=False,reply_to_person=False,other_mentions=False,opportunistic=False):
        now=self.clock();last=self.last.get(str(server),{})
        explicit=mentioned or reply_to_bot or bool(re.search(r'\bgrev\s?mind\b',text,re.I))
        key=(str(server),str(author))
        if stop_requested(text) and (explicit or last.get('author')==str(author)):
            self.muted[key]=now+300;self.last.pop(str(server),None);return 'stop'
        if explicit:self.muted.pop(key,None);return 'direct'
        if self.muted.get(key,0)>now:return 'silent'
        if not reply_to_person and not other_mentions and last.get('author')==str(author) and now-last.get('at',0)<90 and re.search(r'^\s*(what|why|how|no|yes|i meant|you|your|that|it|really|okay|right|can you|do you)\b',text,re.I):return 'direct'
        if opportunistic:
            words=re.findall(r'[^\W\d_]+',re.sub(r'<[@#][^>]*>','',text))
            if len(words)>=self.minimum_words and now-self.last_interjection.get(str(server),-1000)>=self.text_cooldown:return 'consider'
            return 'silent'
        if reply_to_person or other_mentions:return 'silent'
        invitation=r'\b(?:anyone|anybody|someone)\b.{0,60}\b(?:know|explain|help)\b|^\s*(?:what|why|how|when|where|who|will|would|does|is|are|can|should)\b.+\?\s*$'
        if now-self.last_interjection.get(str(server),-1000)>=90 and re.search(invitation,text,re.I|re.S):return 'consider'
        return 'silent'
    def spoke(self,server,author):self.last[str(server)]={'author':str(author),'at':self.clock()}
    def observed(self,server,author):
        last=self.last.get(str(server),{})
        if last and last.get('author')!=str(author):self.last.pop(str(server),None)
    def considered(self,server):self.last_interjection[str(server)]=self.clock()
