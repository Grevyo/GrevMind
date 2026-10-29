import json,pathlib,subprocess,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'tools'))
import shipper

def git(folder,*args):return subprocess.run(['git','-C',str(folder),*args],capture_output=True,text=True,check=True).stdout.strip()

class ShipperTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=pathlib.Path(self.temp.name)
        self.saved=shipper.SHIP,shipper.SOURCE,shipper.TARGETS,shipper.WAIT,shipper.health,shipper.time.sleep
        shipper.SHIP=root/'ship';shipper.SHIP.mkdir();shipper.SOURCE=root/'src';shipper.TARGETS=[root/'app',root/'mirror'];shipper.WAIT=1
        shipper.time.sleep=lambda seconds:None
        src=shipper.SOURCE
        for part in shipper.PARTS:(src/part).mkdir(parents=True);(src/part/'server.py').write_text('new '+part)
        (src/'dashboard'/'page.html').write_text('new page');(src/'secret.env').write_text('not shipped')
        git(src.parent,'init','-q',str(src));git(src,'add','-A')
        git(src,'-c','user.name=t','-c','user.email=t@t','commit','-q','-m','new')
        self.commit=git(src,'rev-parse','HEAD')
        for target in shipper.TARGETS:
            for part in shipper.PARTS:(target/part).mkdir(parents=True);(target/part/'server.py').write_text('old '+part);(target/part/'.shipped').write_text('oldsha')
            (target/'dashboard'/'gone.html').write_text('old only')
    def tearDown(self):
        shipper.SHIP,shipper.SOURCE,shipper.TARGETS,shipper.WAIT,shipper.health,shipper.time.sleep=self.saved
        self.temp.cleanup()
    def test_ships_the_commit_to_every_live_folder(self):
        shipper.health=lambda part:self.commit
        state=shipper.ship(self.commit)
        self.assertEqual((state['state'],state['live']),('shipped',self.commit))
        for target in shipper.TARGETS:
            self.assertEqual((target/'dashboard'/'server.py').read_text(),'new dashboard')
            self.assertEqual((target/'dashboard'/'page.html').read_text(),'new page')
            self.assertFalse((target/'dashboard'/'gone.html').exists())
            self.assertFalse((target/'secret.env').exists())
            self.assertEqual((target/'workbench'/'.shipped').read_text(),self.commit)
    def test_puts_the_old_code_back_when_a_server_does_not_come_back(self):
        def health(part):
            # The workbench never comes back on the new code; both are fine on the old one.
            stamp=(shipper.TARGETS[0]/part/'.shipped').read_text()
            return stamp if stamp=='oldsha' or part=='dashboard' else None
        shipper.health=health
        state=shipper.ship(self.commit)
        self.assertEqual(state['state'],'rolled back');self.assertIn('workbench',state['note'])
        live=shipper.TARGETS[0]
        self.assertEqual((live/'workbench'/'server.py').read_text(),'old workbench')
        self.assertTrue((live/'dashboard'/'gone.html').exists())
        self.assertEqual((live/'dashboard'/'.shipped').read_text(),'oldsha')
    def test_progress_tracks_real_copy_and_health_stages(self):
        from unittest.mock import patch
        snapshots=[];original=shipper.status
        def record(**fields):
            result=original(**fields);snapshots.append(dict(result));return result
        shipper.health=lambda part:self.commit
        with patch.object(shipper,'status',side_effect=record):shipper.ship(self.commit)
        self.assertEqual([s['stage'] for s in snapshots],['prepare','copy','verify',None])
        self.assertEqual([s['completed'] for s in snapshots],[['tests'],['tests','prepare'],['tests','prepare','copy'],['tests','prepare','copy','verify']])
        self.assertTrue(all(s['state']!='shipped' for s in snapshots[:-1]))
    def test_refuses_anything_but_a_full_commit_id(self):
        for bad in ('','HEAD','abc1234','; rm -rf /'):
            with self.assertRaises(ValueError):shipper.ship(bad)

class DashboardShipTests(unittest.TestCase):
    def setUp(self):
        import importlib.util
        sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'dashboard'))
        spec=importlib.util.spec_from_file_location('dash_ship',pathlib.Path(__file__).resolve().parents[1]/'dashboard'/'server.py')
        self.dash=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.dash)
        self.temp=tempfile.TemporaryDirectory();self.dash.SHIP=pathlib.Path(self.temp.name)
        self.asked=[];self.passed=True
        def workbench(method,path,body=None):
            self.asked.append((method,path))
            return 200,json.dumps({'ok':self.passed,'summary':'Ran 1 test'}).encode(),'application/json'
        self.dash.workbench=workbench
    def tearDown(self):self.temp.cleanup()
    def test_ship_asks_the_shipper_only_when_the_tests_pass(self):
        commit='a'*40;request=self.dash.SHIP/'request.json'
        self.passed=False
        self.assertFalse(self.dash.ship(commit)['ok']);self.assertFalse(request.exists())
        self.passed=True
        self.assertTrue(self.dash.ship(commit)['ok'])
        self.assertEqual(json.loads(request.read_text())['commit'],commit)
        self.assertEqual(self.asked[-1],('POST','/projects/grevmind/check'))
        with self.assertRaisesRegex(ValueError,'already under way'):self.dash.ship(commit)
        with self.assertRaises(ValueError):self.dash.ship('HEAD')

    def test_tests_are_visible_and_duplicate_requests_are_rejected(self):
        original=self.dash.workbench
        def checking(*args):
            state=json.loads((self.dash.SHIP/'status.json').read_text())
            self.assertEqual((state['state'],state['stage'],state['completed']),('testing','tests',[]))
            with self.assertRaisesRegex(ValueError,'already under way'):self.dash.ship('b'*40)
            return original(*args)
        self.dash.workbench=checking;self.dash.ship('a'*40)
        state=json.loads((self.dash.SHIP/'status.json').read_text())
        self.assertEqual((state['state'],state['completed']),('queued',['tests']))
    def test_failed_tests_never_report_a_completed_stage(self):
        self.passed=False;self.dash.ship('a'*40)
        state=json.loads((self.dash.SHIP/'status.json').read_text())
        self.assertEqual((state['state'],state['stage'],state['completed']),('failed','tests',[]))
        self.assertFalse((self.dash.SHIP/'request.json').exists())

if __name__=='__main__':unittest.main()
