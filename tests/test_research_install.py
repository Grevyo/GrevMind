import pathlib,subprocess,tempfile,types,unittest
from unittest.mock import patch
from tools.install_research import apply

class ResearchInstallTests(unittest.TestCase):
    def exercise_failure(self,previously_enabled):
        with tempfile.TemporaryDirectory() as temporary:
            base=pathlib.Path(temporary);source=base/'source';source.mkdir();envfile=source/'.env'
            prior='RESEARCH_ENABLED='+('1' if previously_enabled else '0')+'\nWEB_API_KEY=fixture-only\n';envfile.write_text(prior)
            calls=[]
            def run(arguments,**kwargs):
                calls.append(arguments)
                if 'pull' in arguments:raise subprocess.CalledProcessError(1,arguments)
                return types.SimpleNamespace(returncode=0,stdout='healthy',stderr='')
            with patch('tools.install_research.subprocess.run',side_effect=run),patch('tools.install_research.os.chown',create=True),self.assertRaises(subprocess.CalledProcessError):
                apply(base,source,{},['docker','compose','-f','base.yaml'],{},envfile)
            self.assertEqual(envfile.read_text(),prior)
            self.assertTrue(any(command[-6:]==['up','-d','--no-deps','--pull','never','core'] for command in calls))
            stops=[command for command in calls if 'stop' in command]
            self.assertEqual(bool(stops),not previously_enabled)
            if stops:self.assertEqual(stops[0][-3:],['stop','research','search'])
    def test_failure_restores_environment_and_stops_only_new_optional_services(self):self.exercise_failure(False)
    def test_failure_keeps_previously_enabled_research_services(self):self.exercise_failure(True)

if __name__=='__main__':unittest.main()
