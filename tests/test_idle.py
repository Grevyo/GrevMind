import json,pathlib,tempfile,threading,unittest
from unittest.mock import patch
from runtime.idle_server import Controller
from grevmind.core import Core
from grevmind.idle import WakeLines
from grevmind.history import clean,turns

class Backend:
    def __init__(self):self.alive=False;self.starts=0;self.stops=0;self.saves=0;self.on_save=None;self.on_stop=None
    def running(self):return self.alive
    def start(self):self.starts+=1;self.alive=True
    def save(self):
        self.saves+=1
        if self.on_save:self.on_save()
    def stop(self):
        if self.on_stop:self.on_stop()
        self.stops+=1;self.alive=False

class IdleTests(unittest.TestCase):
    def setup_manager(self):
        clock=[0];backend=Backend();manager=Controller(backend,900,clock=lambda:clock[0]);return manager,backend,clock
    def test_900_second_idle_deadline_and_active_request_protection(self):
        manager,backend,clock=self.setup_manager();lease=manager.acquire(True)['lease'];manager.wake(lease)
        clock[0]=1000;self.assertFalse(manager.tick());self.assertEqual(backend.stops,0)
        manager.release(lease);clock[0]=1899;self.assertFalse(manager.tick())
        clock[0]=1900;self.assertTrue(manager.tick());self.assertEqual((backend.saves,backend.stops),(1,1));self.assertEqual(manager.status()['state'],'asleep')
    def test_optional_turn_never_wakes_or_pins_a_sleeping_model(self):
        manager,backend,_=self.setup_manager()
        self.assertFalse(manager.acquire(False)['admitted']);self.assertEqual(backend.starts,0);self.assertEqual(manager.status()['active_requests'],0)
    def test_direct_request_during_save_cancels_unload(self):
        manager,backend,clock=self.setup_manager();lease=manager.acquire(True)['lease'];manager.wake(lease);manager.release(lease)
        backend.on_save=lambda:manager.acquire(True);clock[0]=900
        self.assertFalse(manager.tick());self.assertEqual(backend.stops,0);self.assertEqual(manager.status()['state'],'awake')
    def test_direct_request_during_stop_is_admitted_and_can_restart(self):
        manager,backend,clock=self.setup_manager();lease=manager.acquire(True)['lease'];manager.wake(lease);manager.release(lease)
        incoming=[];backend.on_stop=lambda:incoming.append(manager.acquire(True));clock[0]=900
        self.assertTrue(manager.tick());self.assertTrue(incoming[0]['cold']);manager.wake(incoming[0]['lease']);self.assertEqual(backend.starts,2)
    def test_simultaneous_wakes_start_one_child(self):
        manager,backend,_=self.setup_manager();leases=[manager.acquire(True)['lease'] for _ in range(2)]
        threads=[threading.Thread(target=manager.wake,args=(lease,)) for lease in leases]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        self.assertEqual(backend.starts,1)
    def test_abandoned_admission_expires(self):
        manager,backend,clock=self.setup_manager();lease=manager.acquire(True)['lease'];manager.wake(lease);clock[0]=1801
        self.assertTrue(manager.tick());self.assertFalse(manager.valid(lease))
    def test_unapproved_lines_are_not_usable_and_approved_lines_do_not_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            path=pathlib.Path(folder)/'lines.json';path.write_text(json.dumps({'approved':False,'lines':['unapproved']*36}))
            with self.assertRaises(ValueError):WakeLines(path).pick()
            path.write_text(pathlib.Path('config/wake-lines.json').read_text(encoding='utf8'),encoding='utf8');pool=WakeLines(path);last=None
            for _ in range(150):
                line=pool.pick();self.assertNotEqual(last,line);last=line
    def test_web_wake_line_is_removed_from_model_history(self):
        text='<!-- grevmind:wake -->Wake up.<!-- /grevmind:wake -->\n\nActual answer.'
        self.assertEqual(clean(text),'Actual answer.')
        self.assertEqual(turns([{'role':'assistant','content':text},{'role':'user','content':'Continue'}])[0]['content'],'Actual answer.')
    def test_last_wake_line_survives_a_core_restart(self):
        with tempfile.TemporaryDirectory() as folder,patch('grevmind.idle.secrets.choice',side_effect=lambda values:values[0]):
            state=pathlib.Path(folder)/'last.json';path=pathlib.Path('config/wake-lines.json')
            first=WakeLines(path,state).pick();second=WakeLines(path,state).pick();self.assertNotEqual(first,second)
    def test_cold_line_is_yielded_before_load_and_closing_releases_admission(self):
        class Model:
            def tokens(self,*a,**k):return 100
            def stream(self,*a,**k):yield 'Real reply.'
        class Session:
            def __init__(self,client):self.client=client;self.loaded=False;self.closed=False;created.append(self)
            def acquire(self,direct):return {'admitted':True,'cold':True}
            def wake(self):self.loaded=True
            def close(self):self.closed=True
        created=[]
        with tempfile.TemporaryDirectory() as folder,patch.dict('os.environ',{'IDLE_MANAGED':'1'}),patch('grevmind.core.Session',Session):
            root=pathlib.Path(folder);config=root/'config';config.mkdir()
            for name in ('chat.json','wake-lines.json'):(config/name).write_text(pathlib.Path('config',name).read_text(encoding='utf8'),encoding='utf8')
            (config/'SOUL.md').write_text('Shared identity');core=Core(config,root/'state',client=Model())
            output=core.respond([{'role':'user','content':'Hello'}]);first=next(output)
            self.assertEqual(first.phase,'wake');self.assertFalse(created[0].loaded)
            output.close();self.assertTrue(created[0].closed);self.assertFalse(created[0].loaded)
            output=core.respond([{'role':'user','content':'Hello'}]);first=next(output);rest=''.join(output)
            self.assertIn('Real reply.',rest);self.assertTrue(created[1].loaded);self.assertTrue(created[1].closed)

if __name__=='__main__':unittest.main()
