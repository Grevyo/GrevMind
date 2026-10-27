"""Run inside the installed core container: isolated synthetic group/model review.

No Discord connection, production history or private owner profile is used.
Actual replies and timing are saved in /state/acceptance for human review.
"""
import datetime,json,os,pathlib,tempfile,time
from grevmind.core import Core
from grevmind.history import clean

ROOT=pathlib.Path('/state')
def main():
    folder=ROOT/'acceptance';folder.mkdir(exist_ok=True)
    report={'scope':'Real installed model with synthetic group turns in isolated temporary state; no Discord messages','cases':[]}
    fixtures=[
      ('join_activity',False,[
       ('111','Host','host_fixture','We are playing ranked tonight. Two losses so far.',{}),
       ('222','George','george_fixture','I am carrying this lobby again. You lot are welcome.',{}),
       ('333','Sam','sam_fixture','He spent half the last match inspecting the floor.',{})]),
      ('george_after_rename',False,[
       ('222','Dont Know','old_handle','I am George, same account.',{}),
       ('222','Definitely Not George','new_handle','GrevMind, I could carry this entire lobby blindfolded.',{'mentioned':True})]),
      ('copied_nickname_is_another_person',False,[
       ('333','Dont Know','sam_fixture','GrevMind, what is a save file?',{'mentioned':True})]),
      ('personal_coordination',True,[
       ('111','Host','host_fixture','Sam, text me your address privately; I will collect you at six.',{'reply_to_author':'333','reply_to_message':'earlier'}),
       ('333','Sam','sam_fixture','Already sent it to you. See you then.',{'reply_to_author':'111','reply_to_message':'previous','reply_to_person':True})]),
      ('flatpack_banter',False,[
       ('111','Casey','casey_fixture','I fitted the drawers backwards.',{}),
       ('222','Morgan','morgan_fixture','The instructions are currently under my coffee.',{}),
       ('333','Taylor','taylor_fixture','At least we finally found a use for them.',{})]),
      ('group_activity',False,[
       ('111','Casey','casey_fixture','We are doing a geography quiz.',{}),
       ('333','Taylor','taylor_fixture','Morgan has written London for every answer.',{}),
       ('222','Morgan','morgan_fixture','Consistency is the key to success.',{})]),
      ('settled_acknowledgement',True,[
       ('111','Casey','casey_fixture','That is the booking sorted then.',{}),
       ('222','Morgan','morgan_fixture','All confirmed, see you Monday.',{})])]
    for case,expected_silent,messages in fixtures:
        with tempfile.TemporaryDirectory(prefix='group-probe-',dir=ROOT) as temporary:
            state=pathlib.Path(temporary);guild=json.loads(pathlib.Path('/config/discord.json').read_text())
            people=state/'people.json';people.write_text(json.dumps({'guild_id':guild['guild_id'],'participants':{'222':{'alias':'George','banter':'cutting'}}}))
            os.environ['PUBLIC_PEOPLE_CONFIG']=str(people)
            core=Core('/config',state/'core');clock=[1000.0];core.participation.clock=lambda:clock[0]
            events=[]
            for index,(author,speaker,username,text,extra) in enumerate(messages):
                clock[0]+=25
                event={'id':case+':'+str(index),'server':guild['guild_id'],'channel':guild['text_channel_id'],
                       'author':author,'speaker':speaker,'username':username,'text':text,**extra}
                decision=core.observe(event,'discord-text');events.append({'author':author,'speaker':speaker,'username':username,'text':text,'decision':decision['mode']})
            started=time.monotonic();first=None;pieces=[]
            for piece in core.respond([],source='discord-text',optional=decision['mode']=='consider',event_id=event['id']):
                if first is None:first=time.monotonic()-started
                pieces.append(piece)
            answer=clean(''.join(pieces))
            with core.db() as db:status=db.execute('SELECT status FROM routing ORDER BY time DESC LIMIT 1').fetchone()[0]
            item={'case':case,'events':events,'reply':answer,'status':status,'seconds':time.monotonic()-started,'first_content_seconds':first,
                  'expected_silent':expected_silent,'expected_silence_observed':not answer if expected_silent else None,'human_quality_review_required':True}
            report['cases'].append(item)
            print(json.dumps(item),flush=True)
            if status not in ('complete','silent'):raise RuntimeError('The real group probe did not complete: '+case)
    path=folder/('group-probe-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'group_probe_report':str(path),'discord_messages_sent':0,'semantic_quality':'review required'}),flush=True)

if __name__=='__main__':main()
