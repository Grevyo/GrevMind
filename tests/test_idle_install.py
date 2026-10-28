import copy,hashlib,json,unittest
from tools.install_idle import MANAGED,activate,validate_evidence

class IdleInstallTests(unittest.TestCase):
    def fixture(self):
        runtime=b'tested-runtime'
        initial={'awake_gpu':[{'used_mib':3501}],'timings':{'prompt_n':321}}
        restored={'timings':{'prompt_n':5}}
        data={'status':'checks_passed','restored_services':True,'restoration_errors':[],'candidate_image':'sha256:'+'a'*64,'cases':[
            {'mode':'full','evidence':{'idle_elapsed_seconds':902,'optional_checks_woke_model':False,'asleep_gpu':[{'used_mib':5}],'results':[initial,restored]}},
            {'mode':'without_restore','evidence':{'results':[{'timings':{'prompt_n':321}}]}}]}
        raw=json.dumps(data).encode();receipt={'runtime_image':data['candidate_image'],'report_sha256':hashlib.sha256(raw).hexdigest(),'runtime_sha256':hashlib.sha256(runtime).hexdigest()}
        return data,raw,receipt,runtime
    def test_exact_report_and_runtime_are_required(self):
        data,raw,receipt,runtime=self.fixture();self.assertEqual(validate_evidence(receipt,raw,runtime),data)
        with self.assertRaises(ValueError):validate_evidence(receipt,raw+b' ',runtime)
        with self.assertRaises(ValueError):validate_evidence(receipt,raw,runtime+b' changed')
        receipt['runtime_image']='mutable-tag'
        with self.assertRaises(ValueError):validate_evidence(receipt,raw,runtime)
    def test_failed_restoration_wrong_idle_or_ineffective_cache_cannot_install(self):
        original,_,_,runtime=self.fixture()
        for mutate in (lambda d:d.update(restored_services=False),lambda d:d['cases'][0]['evidence'].update(idle_elapsed_seconds=3),lambda d:d['cases'][0]['evidence'].update(optional_checks_woke_model=True),lambda d:d['cases'][0]['evidence']['results'][1]['timings'].update(prompt_n=321)):
            data=copy.deepcopy(original);mutate(data);raw=json.dumps(data).encode()
            receipt={'runtime_image':data['candidate_image'],'runtime_sha256':hashlib.sha256(runtime).hexdigest(),'report_sha256':hashlib.sha256(raw).hexdigest()}
            with self.assertRaises(ValueError):validate_evidence(receipt,raw,runtime)
    def test_gateway_protocol_only_changes_after_core_postcheck_passes(self):
        calls=[];previous={s:'old-'+s for s in MANAGED};new={s:'new-'+s for s in MANAGED}
        activate(lambda *a:calls.append(a),['compose'],['rollback'],previous,new,lambda value:calls.append(('environment',value)),lambda s:calls.append(('health',s)),lambda:calls.append(('postcheck',)))
        core_start=('compose','up','-d','--no-deps','--pull','never','llama','core')
        gateways=('compose','up','-d','--no-deps','--pull','never','discord','voice')
        self.assertLess(calls.index(core_start),calls.index(('postcheck',)));self.assertLess(calls.index(('postcheck',)),calls.index(gateways))
        self.assertFalse(any('speech' in c or 'search' in c or 'research' in c for c in calls))
    def test_postcheck_failure_restores_environment_and_all_service_images(self):
        calls=[];previous={s:'old-'+s for s in MANAGED};new={s:'new-'+s for s in MANAGED}
        def fail():raise RuntimeError('private cold reply failed')
        with self.assertRaises(RuntimeError):activate(lambda *a:calls.append(a),['compose'],['rollback'],previous,new,lambda value:calls.append(('environment',value)),lambda s:calls.append(('health',s)),fail)
        self.assertIn(('environment',False),calls)
        self.assertIn(('rollback','up','-d','--no-deps','--pull','never','llama','core'),calls)
        self.assertIn(('rollback','up','-d','--no-deps','--pull','never','discord','voice'),calls)
        self.assertNotIn(('compose','up','-d','--no-deps','--pull','never','discord','voice'),calls)
        for service in ('core','discord','voice'):self.assertIn(('docker','image','tag',previous[service],MANAGED[service][1]),calls)
    def test_partial_stop_failure_still_attempts_restoration(self):
        calls=[]
        def run(*args):
            calls.append(args)
            if len(calls)==1:raise RuntimeError('stop interrupted')
        with self.assertRaises(RuntimeError):activate(run,['compose'],['rollback'],{s:'old-'+s for s in MANAGED},{s:'new-'+s for s in MANAGED},lambda value:calls.append(('environment',value)),lambda s:None,lambda:None)
        self.assertIn(('environment',False),calls);self.assertIn(('rollback','up','-d','--no-deps','--pull','never','discord','voice'),calls)

if __name__=='__main__':unittest.main()
