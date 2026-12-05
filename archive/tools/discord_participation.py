"""Decide whether a shared-channel message addresses GrevMind or merits consideration."""
import re
def participation_mode(text,*,bot_mentioned=False,reply_to_bot=False,reply_to_person=False,recent_followup=False,other_mentions=False):
    if bot_mentioned or reply_to_bot or re.search(r'\bgrev\s?mind\b',text,re.I):return 'direct'
    if reply_to_person or other_mentions:return 'silent'
    if recent_followup and re.search(r'^\s*(?:what|why|how|no|yes|nothing|i meant|i want you|you|your|that|it|really|okay|right|can you|do you)\b',text,re.I):return 'direct'
    invitation=r'\b(?:anyone|anybody|someone|somebody)\b.{0,60}\b(?:know|explain|help|understand|answer)\b|^\s*(?:what|why|how|when|where|who|will|would|does|is|are|can|should)\b.+\?\s*$'
    return 'consider' if re.search(invitation,text,re.I|re.S) else 'silent'
def stop_requested(text):
    text=re.sub(r'^\s*@?grev\s?mind[,:]?\s*','',text,flags=re.I)
    return bool(re.search(r'^\s*(?:please\s+)?(?:stop (?:replying|responding|talking)|be quiet|shut up|leave me alone)\b',text,re.I))

