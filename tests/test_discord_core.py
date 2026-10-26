import json,pathlib,tempfile,unittest
from grevmind.core import Core
from grevmind.history import footer

class Provider:
    def tokens(self,messages):return 500
    def stream(self,messages,settings,deep=False,usage=None):
        usage.update(prompt_tokens=500,completion_tokens=10);yield 'Actual generated reply'

class SharedDiscordTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);config=self.root/'config';config.mkdir()
        (config/'chat.json').write_text(pathlib.Path('config/chat.json').read_text())
        (config/'SOUL.md').write_text('One identity')
        (config/'discord.json').write_text(json.dumps({'guild_id':'guild','text_channel_id':'text'}))
        self.core=Core(config,self.root/'state',Provider())
    def tearDown(self):self.tmp.cleanup()
    def event(self,identifier,author,text,**extra):
        return dict(id=identifier,server='guild',channel='text',author=author,speaker=author,text=text,**extra)
    def test_three_speakers_share_public_history_without_automatic_peer_replies(self):
        first=self.core.observe(self.event('1','Brev','GrevMind, I fixed the door.'),'discord-text')
        self.assertEqual(first['mode'],'direct')
        reply=''.join(self.core.respond(self.core.public_turns('1'),source='discord-text'))
        self.core.delivered({'event_id':'1','text':reply},'discord-text')
        second=self.core.observe(self.event('2','George','Did you see that, Sam?',reply_to_person=True),'discord-text')
        third=self.core.observe(self.event('3','Sam','Yes, George.',other_mentions=True),'discord-text')
        self.assertEqual(second['mode'],'silent');self.assertEqual(third['mode'],'silent')
        latest=self.core.observe(self.event('4','Brev','What did I fix?',reply_to_bot=True),'discord-text')
        self.assertEqual(latest['mode'],'direct')
        history=self.core.public_turns('4');self.assertEqual([m.get('name') for m in history if m['role']=='user'],['Brev','George','Sam','Brev'])
        self.assertNotIn('grevmind:meta',str(history));self.assertEqual(len(history),5)
    def test_duplicate_event_cannot_replace_an_earlier_speaker_or_message(self):
        self.core.observe(self.event('1','Brev','GrevMind hello'),'discord-text')
        duplicate=self.core.observe(self.event('1','Imposter','Different message'),'discord-text')
        self.assertTrue(duplicate['duplicate']);self.assertEqual(self.core.public.author('1'),'Brev')
        self.assertNotIn('Different message',str(self.core.public_turns('1')))
    def test_voice_and_text_use_the_same_public_store_and_quiet_is_respected(self):
        self.core.observe(self.event('1','Brev','GrevMind hello'),'discord-text')
        self.core.delivered({'event_id':'1','text':'Hello'+footer('model','fast','r')},'discord-text')
        stop=self.core.observe(self.event('2','George','shut up',interrupting_bot=True),'discord-voice')
        self.assertEqual(stop['mode'],'stop')
        quiet=self.core.observe(self.event('3','Sam','Anyone know the score?'),'discord-voice')
        self.assertEqual(quiet['mode'],'silent')
        resumed=self.core.observe(self.event('4','George','GrevMind, explain that'),'discord-voice')
        self.assertEqual(resumed['mode'],'direct');self.assertIn('Hello',str(self.core.public_turns('4')))
    def test_other_guild_or_text_channel_is_rejected_before_storage(self):
        wrong=self.event('1','Brev','Hi');wrong['server']='another'
        with self.assertRaises(PermissionError):self.core.observe(wrong,'discord-text')
        wrong['server']='guild';wrong['channel']='another'
        with self.assertRaises(PermissionError):self.core.observe(wrong,'discord-text')
        self.assertEqual(self.core.public.turns('guild'),[])

if __name__=='__main__':unittest.main()
