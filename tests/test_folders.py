import json,os,pathlib,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'dashboard'));sys.path.insert(0,str(ROOT/'workbench'))
import chat,server

class ChatFolderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.old=chat.DATA;chat.DATA=pathlib.Path(self.temp.name)
    def tearDown(self):chat.DATA=self.old;self.temp.cleanup()
    def test_folders_pins_archive_and_rename(self):
        one,two=chat.create(),chat.create()
        work=chat.save_folder(None,{'name':'  Work  stuff '})
        self.assertEqual(chat.folders(),[{'id':work,'name':'Work stuff'}])
        chat.update(one,{'folder':work,'pinned':True,'title':'Budget'})
        chat.update(two,{'archived':True})
        found={item['id']:item for item in chat.chats()}
        self.assertEqual((found[one]['folder'],found[one]['pinned'],found[one]['title']),(work,True,'Budget'))
        self.assertTrue(found[two]['archived'])
        with self.assertRaises(ValueError):chat.update(one,{'folder':'f'*32})
        with self.assertRaises(ValueError):chat.update(one,{'title':'   '})
        chat.save_folder(work,{'name':'Jobs'});self.assertEqual(chat.folders()[0]['name'],'Jobs')
        chat.delete_folder(work)
        self.assertEqual(chat.folders(),[])
        self.assertIsNone({item['id']:item for item in chat.chats()}[one]['folder'])  # chats survive their folder

class ProjectFolderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=pathlib.Path(self.temp.name)
        self.old=server.WORK,server.STATE
        server.WORK=root/'work';server.STATE=server.WORK/'.grevmind';server.STATE.mkdir(parents=True);server.Project.cache.clear()
    def tearDown(self):
        server.WORK,server.STATE=self.old;server.Project.cache.clear();self.temp.cleanup()
    def test_folders_rename_pin_archive_and_restore(self):
        project=server.Project.get(server.create({'name':'Football'}))
        folder=server.folder_action(['folders'],{'name':'Games'})['id']
        server.update(project,{'folder':folder,'pinned':True,'name':'Super Football'})
        summary=project.summary()
        self.assertEqual((summary['folder'],summary['pinned'],summary['name']),(folder,True,'Super Football'))
        with self.assertRaises(ValueError):server.update(project,{'folder':'abcdefabcdef'})
        # Archive the way the page does, then bring it back with its chat.
        archive=server.WORK/'.archive';archive.mkdir()
        (project.dir/'.git').exists()
        import shutil
        shutil.move(str(project.dir),str(archive/'football-20261029-010203'));shutil.move(str(project.state),str(archive/'football-20261029-010203.chat'))
        server.Project.cache.clear()
        self.assertEqual([item['name'] for item in server.archived()],['Super Football'])
        slug=server.restore('football-20261029-010203')
        self.assertEqual(slug,'football')
        restored=server.Project.get(slug)
        self.assertEqual(restored.meta()['name'],'Super Football')
        self.assertEqual(restored.events[-1]['text'],'Restored from the archive')
        self.assertEqual(server.archived(),[])
        with self.assertRaises(KeyError):server.restore('../etc-20261029-010203')
        server.folder_action(['folders',folder],{'delete':True})
        self.assertIsNone(restored.summary()['folder'])

if __name__=='__main__':unittest.main()
