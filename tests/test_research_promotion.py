import hashlib,json,pathlib,tempfile,unittest
from tools.promote_research import runtime_files,validate
from tools.update_research_sources import promote

class ReviewedPromotionTests(unittest.TestCase):
    def fixture(self,root):
        files={'grevmind/example.py':b'# reviewed code\n','research/publishers.json':b'{"version":3}'}
        for name,content in files.items():
            path=root/name;path.parent.mkdir(exist_ok=True);path.write_bytes(content)
        manifest={'files':{name:hashlib.sha256(content).hexdigest() for name,content in files.items()}}
        raw=b'{"cases":[]}'
        receipt={'report':'research-sources-20261028T083211Z.json','report_sha256':hashlib.sha256(raw).hexdigest(),'started_utc':'20261028T082917Z','snapshot':'research-source-images-20261028T082917Z.json','publisher_policy_version':3,
          'images':{'core':'sha256:'+'a'*64,'research':'sha256:'+'b'*64},'runtime_files':{service:runtime_files(manifest,service) for service in ('core','research')}}
        return manifest,raw,receipt
    def test_reviewed_report_and_runtime_sources_are_bound_together(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory);manifest,raw,receipt=self.fixture(root)
            self.assertEqual(validate(receipt,raw,manifest,root,'20261028T083211Z'),{'cases':[]})
            with self.assertRaisesRegex(ValueError,'report changed'):validate(receipt,raw+b' ',manifest,root,'20261028T083211Z')
    def test_runtime_edits_stop_promotion_even_when_the_manifest_did_not_change(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory);manifest,raw,receipt=self.fixture(root)
            (root/'grevmind/example.py').write_text('# different code\n')
            with self.assertRaisesRegex(ValueError,'runtime file changed'):validate(receipt,raw,manifest,root,'20261028T083211Z')
    def test_omitted_runtime_hashes_and_nonimmutable_images_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory);manifest,raw,receipt=self.fixture(root)
            old=receipt['runtime_files']['core'];receipt['runtime_files']['core']={}
            with self.assertRaises(ValueError):validate(receipt,raw,manifest,root,'20261028T083211Z')
            receipt['runtime_files']['core']=old;receipt['images']['core']='latest'
            with self.assertRaisesRegex(ValueError,'immutable'):validate(receipt,raw,manifest,root,'20261028T083211Z')
    def test_failed_deployed_connection_restores_old_images(self):
        calls=[]
        def run(*args):calls.append(args)
        def postcheck():raise RuntimeError('Wrong research policy')
        with self.assertRaisesRegex(RuntimeError,'Wrong research policy'):
            promote(run,['docker','compose'],{'core':'old-core','research':'old-research'},{'core':'new-core','research':'new-research'},lambda name:None,postcheck=postcheck)
        self.assertIn(('docker','image','tag','old-core','grevmind-core:rework'),calls)
        self.assertIn(('docker','image','tag','old-research','grevmind-research:local'),calls)

if __name__=='__main__':unittest.main()
