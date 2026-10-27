import copy,pathlib,tempfile,unittest
from tools.connect_webui import SECTIONS,settings_transaction

class SettingsAPI:
    def __init__(self):
        self.data={get:{'preserved':'fixture'} for get,_ in SECTIONS};self.writes=[];self.fail=False
        self.data['/openai/config'].update(ENABLE_OPENAI_API=True,OPENAI_API_BASE_URLS=['http://old-router/v1'],OPENAI_API_KEYS=['old-fixture-key'],OPENAI_API_CONFIGS={})
        self.data['/ollama/config'].update(ENABLE_OLLAMA_API=True,OLLAMA_BASE_URLS=['http://old-ollama:11434'])
    def __call__(self,path,data=None):
        if data is None:return copy.deepcopy(self.data[path])
        get=next(get for get,post in SECTIONS if post==path)
        if self.fail and data.get('DEFAULT_MODELS')=='grevmind':self.fail=False;raise OSError('Fixture settings failure')
        self.data[get]=copy.deepcopy(data);self.writes.append(path)

class MigrationTests(unittest.TestCase):
    def test_api_failure_restores_the_original_connections(self):
        api=SettingsAPI();before=copy.deepcopy(api.data);api.fail=True
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError,'previous connection settings restored'):
                settings_transaction(api,'new-fixture-key',pathlib.Path(tmp)/'backup.json',lambda _:None)
        self.assertEqual(api.data,before)
    def test_failed_generation_verification_restores_every_changed_section(self):
        api=SettingsAPI();before=copy.deepcopy(api.data)
        def verify(_):raise RuntimeError('Fixture model unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):settings_transaction(api,'new-fixture-key',pathlib.Path(tmp)/'backup.json',verify)
        self.assertEqual(api.data,before)
    def test_repeat_does_not_rewrite_unchanged_settings(self):
        api=SettingsAPI()
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)/'backup.json'
            settings_transaction(api,'new-fixture-key',path,lambda _:None)
            self.assertEqual(api.data['/ollama/config']['OLLAMA_BASE_URLS'],['http://old-ollama:11434'])
            self.assertEqual(api.data['/api/v1/tasks/config']['preserved'],'fixture')
            api.writes.clear();settings_transaction(api,'new-fixture-key',path,lambda _:None)
            self.assertEqual(api.writes,[])

if __name__=='__main__':unittest.main()
