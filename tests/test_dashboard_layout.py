"""Browser regressions with local dashboard assets and stubbed model/workbench APIs.
Run with: python -m unittest discover -s tests -p test_dashboard_layout.py
Requires optional playwright and its Chromium browser; never calls a model.
"""
import ast,json,pathlib,unittest
from urllib.parse import urlsplit
try:
    from playwright.sync_api import sync_playwright,expect
except ImportError:
    sync_playwright=None

ROOT=pathlib.Path(__file__).resolve().parents[1]/'dashboard'
HEADER=next(ast.literal_eval(n.value).decode() for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='HEADER' for t in n.targets))

@unittest.skipUnless(sync_playwright,'Optional Playwright browser tests')
class DashboardLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        try:cls.browser=cls.pw.chromium.launch()
        except Exception as error:
            cls.pw.stop();raise unittest.SkipTest(str(error))
    @classmethod
    def tearDownClass(cls):cls.browser.close();cls.pw.stop()
    def setUp(self):
        self.context=self.browser.new_context(viewport={'width':1440,'height':1000})
        self.page=self.context.new_page();self.errors=[];self.posts=[]
        self.page.on('pageerror',lambda error:self.errors.append(str(error)))
        self.page.route('**/*',self.route)
    def tearDown(self):self.context.close()
    def route(self,route):
        request=route.request;path=urlsplit(request.url).path
        pages={'/':'index.html','/chat':'chat.html','/code':'code.html','/rate':'rate.html'}
        if path in pages:
            route.fulfill(body=(ROOT/pages[path]).read_text().replace('<!--GM-HEADER-->',HEADER),content_type='text/html',headers={'Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'"});return
        if path in ['/ui.js','/ui.css']:
            route.fulfill(body=(ROOT/path[1:]).read_text(),content_type='text/javascript' if path.endswith('js') else 'text/css');return
        if path in ['/logo.png','/favicon.png','/icon.png']:
            route.fulfill(body=(ROOT/'assets'/path[1:]).read_bytes(),content_type='image/png');return
        if path=='/api/ship' and hasattr(self,'ship_state'):
            if getattr(self,'ship_offline',False):route.fulfill(status=503,body='{}');return
            if request.method=='POST':
                self.posts.append((path,request.post_data_json))
                self.ship_state['status']={'commit':'a'*40,'state':'testing','stage':'tests','completed':[],'note':'Running checkpoint tests','at':2}
                route.fulfill(body=json.dumps(getattr(self,'ship_test_result',{'ok':True})),content_type='application/json')
            else:route.fulfill(body=json.dumps(self.ship_state),content_type='application/json')
            return
        if request.method=='POST':self.posts.append((path,request.post_data_json))
        data=[]
        if path=='/api/state':data={'state':'asleep'}
        elif path=='/api/status':data={'lifecycle':{},'gpus':[None,None],'host':None,'code':getattr(self,'usage_team',None),'services':[],'requests':[],'last_day':[],'tools':[],'discord':[],'at':0}
        elif path=='/api/code/agents':data=getattr(self,'usage_team',[{'id':'codex','name':'Codex','ready':True,'kind':'local','models':[]}])
        elif path=='/api/code/projects/demo':data={'name':'Demo','brief':'Existing brief','handoff':'Existing handoff','running':None,'events':[{'n':1,'type':'done','agent':'codex','seconds':1,'ok':True,'question':True,'options':['Keep layout','Reset layout']}]}
        elif path.endswith('/events'):route.fulfill(status=503,body='{}');return
        elif path=='/api/models':data=[{'id':'grevmind','name':'GrevMind Auto'}]
        elif path=='/api/blind':data={'scenarios':[{'id':str(i),'source':'web','messages':[{'role':'user','content':'Hello'}],'replies':[{'id':'a','text':'Hello there'}]} for i in range(2)],'rated':{}}
        route.fulfill(body=json.dumps(data),content_type='application/json')
    def open(self,path,width=1440):
        self.page.set_viewport_size({'width':width,'height':1000});self.page.goto('http://dashboard.test'+path);self.page.wait_for_timeout(150)
    def arrange(self,name):
        self.page.get_by_role('button',name='Layout',exact=True).click()
        self.page.get_by_label('Panels to arrange').select_option(label=name)
        self.page.wait_for_timeout(80)
    def order(self,selector):return self.page.locator(selector).evaluate('(e)=>Number(e.style.order)||0')
    def drag(self,name,target):
        source=self.page.get_by_role('button',name='Move '+name,exact=True).bounding_box()
        dest=self.page.locator(target).bounding_box()
        self.page.mouse.move(source['x']+8,source['y']+8);self.page.mouse.down()
        self.page.mouse.move(dest['x']+dest['width']/2,dest['y']+min(90,dest['height']/2),steps=10);self.page.mouse.up()
    def test_code_drag_persists_resets_and_preserves_controls(self):
        self.open('/code');self.arrange('Main panels');self.drag('Sidebar','#studio')
        self.assertGreater(self.order('#side'),self.order('#studio'))
        self.page.get_by_role('button',name='Done',exact=True).click()
        self.page.locator('#sideMin').click();self.assertIn('min',self.page.locator('#side').get_attribute('class'))
        self.page.locator('#side').click();self.assertNotIn('min',self.page.locator('#side').get_attribute('class') or '')
        self.page.reload();self.assertGreater(self.order('#side'),self.order('#studio'))
        self.arrange('Main panels');self.page.get_by_role('button',name='Reset page',exact=True).click()
        self.assertEqual(self.order('#side'),0);self.assertEqual(self.order('#studio'),0)
        self.page.get_by_role('button',name='Done',exact=True).click();self.page.locator('#new').click()
        self.assertTrue(self.page.locator('#newBox').is_visible());self.assertEqual(self.errors,[])
    def test_chat_draft_keyboard_and_phone_drawer(self):
        for width in [1440,390]:
            with self.subTest(width=width):
                self.open('/chat',width);self.page.locator('#box').fill('Keep this draft')
                self.arrange('Conversation');handle=self.page.get_by_role('button',name='Move Message box',exact=True)
                handle.press('ArrowUp');self.assertLess(self.order('#form'),self.order('#log'))
                handle.press('ArrowDown');self.assertGreater(self.order('#form'),self.order('#log'))
                self.page.get_by_role('button',name='Done',exact=True).click()
                self.assertEqual(self.page.locator('#box').input_value(),'Keep this draft')
                self.page.locator('#modelBtn').click();self.assertTrue(self.page.locator('#models').is_visible())
                if width==390:
                    self.page.locator('#menu').click();self.assertIn('open',self.page.locator('#side').get_attribute('class'))
                    self.page.locator('.gm-scrim').click(position={'x':375,'y':300})
                    self.assertNotIn('open',self.page.locator('#side').get_attribute('class') or '')
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
        self.assertEqual(self.errors,[])
    def test_status_pointer_and_phone_touch_and_separate_layout(self):
        self.open('/');self.arrange('Page sections');self.drag('Main GPU','#gpu1')
        self.assertGreater(self.order('#gpu0'),self.order('#gpu1'))
        self.page.set_viewport_size({'width':390,'height':1000});self.page.wait_for_timeout(100)
        self.assertEqual(self.order('#gpu0'),0)
        # Native touch input exercises pointer capture and touch-action, not HTML drag/drop.
        source=self.page.get_by_role('button',name='Move Main GPU',exact=True).bounding_box();dest=self.page.locator('#gpu1').bounding_box()
        cdp=self.context.new_cdp_session(self.page)
        cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':source['x']+8,'y':source['y']+8}]})
        cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':dest['x']+10,'y':dest['y']+10}]})
        cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
        self.assertGreater(self.order('#gpu0'),self.order('#gpu1'))
        self.page.get_by_role('button',name='Done',exact=True).click()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)
        self.assertEqual(self.errors,[])
    def test_blind_dynamic_cards_and_rating_after_move(self):
        for width in [1440,390]:
            with self.subTest(width=width):
                self.open('/rate',width);self.arrange('Blind test cards')
                self.page.get_by_role('button',name='Move Conversation 1',exact=True).press('ArrowUp')
                self.assertEqual(self.order('[data-layout-key="1"]'),0)
                self.page.get_by_role('button',name='Done',exact=True).click()
                card=self.page.locator('[data-layout-key="1"]');card.get_by_role('button',name='5',exact=True).click();card.get_by_role('radio').check()
                card.locator('textarea').fill('Still works');card.get_by_role('button',name='Save',exact=True).click()
                self.page.wait_for_timeout(50);self.assertIn('done',card.get_attribute('class'))
                self.assertEqual(self.posts[-1],('/api/rate',{'scenario':'1','scores':{'a':5},'best':'a','note':'Still works'}))
                self.page.reload();self.assertEqual(self.order('[data-layout-key="1"]'),0)
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
        self.assertEqual(self.errors,[])
    def test_code_phone_drag_question_choices_and_drawers(self):
        self.open('/code#demo',390);self.arrange('Main panels');self.drag('Sidebar','#studio')
        self.assertGreater(self.order('#side'),self.order('#studio'))
        self.page.get_by_role('button',name='Done',exact=True).click()
        self.page.get_by_role('button',name='Keep layout',exact=True).click()
        self.assertEqual(self.posts[-1][0],'/api/code/projects/demo/run')
        self.assertEqual(self.posts[-1][1]['message'],'Keep layout')
        self.page.locator('#menu').click();self.page.locator('#studioBtn').click()
        self.assertIn('open',self.page.locator('#studio').get_attribute('class'))
        self.page.locator('.gm-scrim').click(position={'x':10,'y':300})
        self.assertNotIn('open',self.page.locator('#studio').get_attribute('class'))
        self.page.locator('#notesBtn').click();self.assertTrue(self.page.locator('#brief').is_visible())
        self.assertEqual(self.page.locator('#brief').input_value(),'Existing brief')
        self.page.locator('.gm-scrim').click(position={'x':10,'y':300})
        self.assertNotIn('open',self.page.locator('#notes').get_attribute('class'))
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),390)
        self.assertEqual(self.errors,[])
    def test_header_reorder_and_narrow_phone(self):
        for path in ['/chat','/code','/','/rate']:
            with self.subTest(path=path):
                self.open(path,320);self.arrange('Header')
                self.page.get_by_role('button',name='Move Navigation',exact=True).press('ArrowLeft')
                self.page.get_by_role('button',name='Done',exact=True).click()
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),320)
                self.assertEqual(self.page.locator('.gm-nav a').count(),4)
        self.assertEqual(self.errors,[])
    def test_usage_charts_resets_and_missing_readings(self):
        import time
        now=time.time()
        self.usage_team=[{'id':id,'name':name,'kind':'cloud','ready':True,'models':[],
                         'usage':{'checked':now,'windows':[{'label':'5h','used':used,'resets_at':now+3600},{'label':'week','used':100,'resets_at':'2099-01-01T00:00:00Z'}]}}
                        for id,name,used in [('codex','Codex',0),('claude','Claude',65)]]
        for path in ['/code#demo','/']:
            for width in [1440,390,320]:
                with self.subTest(path=path,width=width):
                    self.open(path,width)
                    codex=self.page.get_by_role('region',name='Codex usage');claude=self.page.get_by_role('region',name='Claude usage')
                    self.assertIn('0% used · 100% remaining',codex.inner_text())
                    self.assertIn('65% used · 35% remaining',claude.inner_text())
                    self.assertIn('100% used · 0% remaining',claude.inner_text())
                    self.assertIn('Resets in 1h',codex.inner_text());self.assertIn('Weekly limit',codex.inner_text())
                    self.assertEqual(codex.get_by_role('button',name='Upgrade').count(),0)
                    self.assertEqual(codex.locator('svg').count(),1)
                    for card in [codex,claude]:
                        outer=card.locator('circle[data-window="5h"][data-part="used"]')
                        inner=card.locator('circle[data-window="week"][data-part="used"]')
                        self.assertGreater(float(outer.get_attribute('r')),float(inner.get_attribute('r')))
                        for coordinate in ['cx','cy']:self.assertEqual(outer.get_attribute(coordinate),inner.get_attribute(coordinate))
                        ring=card.locator('svg').bounding_box();bounds=card.bounding_box()
                        self.assertAlmostEqual(ring['x']+ring['width']/2,bounds['x']+bounds['width']/2,delta=1)
                        self.assertEqual(card.evaluate('(e)=>getComputedStyle(e).textAlign'),'center')
                    self.assertNotEqual(codex.locator('.gm-allowance-heading').evaluate('(e)=>getComputedStyle(e).color'),claude.locator('.gm-allowance-heading').evaluate('(e)=>getComputedStyle(e).color'))
                    self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
        self.usage_team[0]['usage']=None
        self.usage_team[1]['usage']['windows'][0].update(used=None,resets_at=now-60)
        self.open('/code#demo')
        self.assertEqual(self.page.locator('[data-agent="codex"] .gm-allowance-text').filter(has_text='Usage unavailable').count(),2)
        self.assertIn('Reset time unavailable',self.page.locator('[data-agent="codex"]').inner_text())
        self.assertIn('Reset due · awaiting update',self.page.locator('[data-agent="claude"]').inner_text())
        self.assertNotIn('usage shows after its first turn',self.page.locator('#usage').inner_text())
        self.assertEqual(self.errors,[])
    def test_usage_sections_remain_when_status_source_is_unavailable(self):
        self.open('/')
        for name in ['Codex usage','Claude usage']:
            card=self.page.get_by_role('region',name=name)
            self.assertIn('5-hour limit',card.inner_text());self.assertIn('Weekly limit',card.inner_text())
            self.assertEqual(card.locator('.gm-allowance-text').filter(has_text='Usage unavailable').count(),2)
        self.assertEqual(self.errors,[])
    def test_usage_failure_reason_and_last_known_state_on_both_pages(self):
        self.usage_team=[{'id':'claude','name':'Claude','kind':'cloud','ready':True,'models':[],
                         'usage':{'windows':[],'reason':'Claude is limiting usage checks. Retrying automatically.'}}]
        for path in ['/code#demo','/']:
            for width in [1440,390]:
                self.open(path,width);card=self.page.get_by_role('region',name='Claude usage')
                self.assertIn('limiting usage checks',card.inner_text());self.assertEqual(card.locator('[data-part="used"]').count(),0)
                self.assertNotIn('Upgrade',card.inner_text())
        usage=self.usage_team[0]['usage'];usage.update(stale=True,checked=1000,windows=[{'label':'5h','used':42}])
        for path in ['/code#demo','/']:
            self.open(path);card=self.page.get_by_role('region',name='Claude usage')
            self.assertIn('Last known usage',card.inner_text());self.assertIn('42% used · 58% remaining',card.inner_text())
            self.assertIn('Last reported',card.inner_text());self.assertIn('limiting usage checks',card.inner_text())
        self.assertEqual(self.errors,[])
    def test_no_upgrade_and_live_countdown(self):
        self.page.clock.install();self.open('/code')
        self.page.evaluate("""()=>{const u=document.getElementById('usage');u.replaceChildren(
          GM.allowance({id:'codex',name:'Codex',upgrade_url:'javascript:alert(1)'}),
          GM.allowance({id:'claude',name:'Claude',upgrade_url:'https://example.test/upgrade',usage:{windows:[{label:'5h',used:25,resets_at:Date.now()/1000+61}]}}))}""")
        self.assertEqual(self.page.locator('#usage button,#usage a').count(),0)
        self.assertIn('Resets in 2m',self.page.locator('[data-agent="claude"]').inner_text())
        self.page.clock.fast_forward(31000)
        self.assertIn('Resets in 1m',self.page.locator('[data-agent="claude"]').inner_text())
        self.assertEqual(self.errors,[])
    def test_shipping_modal_real_stages_reconnect_and_completion(self):
        self.page.clock.install()
        for width in [1440,390]:
            with self.subTest(width=width):
                self.page.goto('about:blank')
                self.ship_state={'ready':True,'project':'demo','head':'a'*40,'live':'b'*40,'commits':[{'subject':'Checkpoint example'}],'status':{}}
                self.open('/code#demo',width)
                dialogs=[];self.page.on('dialog',lambda d:(dialogs.append(d.type),d.dismiss()))
                self.page.locator('#shipBtn').click();self.assertTrue(self.page.locator('#shipBox').is_visible())
                expect(self.page.locator('#shipCommits')).to_contain_text('Checkpoint example')
                before=len(self.posts);self.page.locator('#shipClose').click();self.assertEqual(len(self.posts),before)
                self.page.locator('#shipBtn').click();self.page.locator('#shipConfirm').click()
                self.page.clock.fast_forward(3100);self.page.wait_for_timeout(150)
                expect(self.page.locator('[data-stage="tests"]')).to_have_attribute('data-state','running')
                progress=self.page.locator('[data-stage="tests"] progress');self.assertIsNone(progress.get_attribute('value'))
                self.assertNotIn('Checkpoint is live',self.page.locator('#shipTitle').inner_text())
                self.page.locator('#shipClose').click();self.assertTrue(self.page.locator('#shipNotice').is_visible())
                self.ship_state['status'].update(state='shipping',stage='copy',completed=['tests','prepare'],note='Copying files',at=3)
                self.page.clock.fast_forward(3100);self.page.wait_for_timeout(150);self.page.locator('#shipDetails').click()
                self.assertEqual(self.page.locator('[data-stage="tests"] progress').get_attribute('value'),'1')
                self.assertIsNone(self.page.locator('[data-stage="copy"] progress').get_attribute('value'))
                self.ship_state['status'].update(stage='verify',completed=['tests','prepare','copy'],note='Checking services',at=4)
                self.page.clock.fast_forward(3100);self.page.wait_for_timeout(150)
                self.assertIsNone(self.page.locator('[data-stage="verify"] progress').get_attribute('value'))
                self.ship_offline=True;self.page.clock.fast_forward(3100);self.page.wait_for_timeout(150)
                expect(self.page.locator('#shipMessage')).to_contain_text('Connection interrupted')
                self.assertFalse(self.page.locator('#shipReload').is_visible());self.ship_offline=False
                self.ship_state['status'].update(state='shipped',stage=None,completed=['tests','prepare','copy','verify'],note='Live now',at=5)
                self.page.clock.fast_forward(3100);self.page.wait_for_timeout(150)
                expect(self.page.locator('#shipTitle')).to_have_text('Checkpoint is live')
                self.assertTrue(self.page.locator('#shipReload').is_visible());self.assertEqual(dialogs,[])
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
                self.page.locator('#shipClose').click()
        self.assertEqual(self.errors,[])
    def test_shipping_resume_and_failure(self):
        self.page.clock.install()
        self.ship_state={'ready':True,'project':'demo','head':'a'*40,'commits':[],
                         'status':{'state':'shipping','stage':'verify','commit':'a'*40,'completed':['tests','prepare','copy'],'note':'Checking services','at':3}}
        self.open('/code#demo',390);self.page.locator('#shipDetails').click()
        self.assertIsNone(self.page.locator('[data-stage="verify"] progress').get_attribute('value'))
        self.ship_state['status'].update(state='rolling back',stage='rollback',note='Restoring previous version',at=4)
        self.page.clock.fast_forward(3100);self.page.wait_for_timeout(150)
        self.assertIsNone(self.page.locator('[data-stage="rollback"] progress').get_attribute('value'))
        self.ship_state['status'].update(state='rolled back',completed=['tests','prepare','copy','rollback'],note='Previous version restored',at=5)
        self.page.clock.fast_forward(3100);self.page.wait_for_timeout(150)
        expect(self.page.locator('#shipTitle')).to_have_text('Shipping rolled back')
        self.assertFalse(self.page.locator('#shipReload').is_visible())
        self.assertEqual(self.page.locator('[data-stage="verify"] progress').get_attribute('value'),'0')
        self.assertEqual(self.errors,[])
    def test_shipping_test_failure_and_usage_below_composer(self):
        self.ship_state={'ready':True,'project':'demo','head':'a'*40,'commits':[{'subject':'Test checkpoint'}],'status':{}}
        self.ship_test_result={'ok':False,'output':'Fixture test failed'}
        self.open('/code#demo',390)
        form=self.page.locator('#form').bounding_box();usage=self.page.locator('#usage').bounding_box()
        self.assertGreaterEqual(usage['y'],form['y']+form['height']-1)
        self.page.locator('#shipBtn').click();self.page.locator('#shipConfirm').click()
        expect(self.page.locator('#shipTitle')).to_have_text('Not shipped')
        self.assertIn('Fixture test failed',self.page.locator('#shipOutput').inner_text())
        self.assertEqual(self.page.locator('[data-stage="tests"] progress').get_attribute('value'),'0')
        self.assertFalse(self.page.locator('#shipReload').is_visible());self.assertEqual(self.errors,[])
    def test_studio_fills_frame_without_stretching_or_letterboxing(self):
        for width,height in [(1440,1000),(1280,720),(390,844),(320,667)]:
            with self.subTest(width=width,height=height):
                self.page.goto('about:blank');self.open('/code#demo',width)
                self.page.set_viewport_size({'width':width,'height':height})
                if width<=820:
                    self.page.locator('#menu').click();self.page.locator('#studioBtn').click()
                self.page.wait_for_timeout(250)
                geometry=self.page.locator('#office').evaluate("""e=>{const r=e.getBoundingClientRect(),v=e.viewBox.baseVal,m=e.getScreenCTM();return {width:r.width,height:r.height,drawWidth:v.width*m.a,drawHeight:v.height*m.d,scaleX:m.a,scaleY:m.d}}""")
                self.assertAlmostEqual(geometry['width'],geometry['drawWidth'],delta=1)
                self.assertAlmostEqual(geometry['height'],geometry['drawHeight'],delta=1)
                self.assertAlmostEqual(geometry['scaleX'],geometry['scaleY'],places=5)
                if width>820:
                    self.page.locator('#officeMin').click();self.assertIn('min',self.page.locator('#studio').get_attribute('class'))
                    self.page.locator('#studio').click();self.assertNotIn('min',self.page.locator('#studio').get_attribute('class'))
                else:
                    self.page.locator('#officeMin').click();self.assertNotIn('open',self.page.locator('#studio').get_attribute('class'))
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
        self.assertEqual(self.errors,[])
    def test_chat_error_stays_visible_and_link_keeps_the_chats_mode(self):
        chat_id='d'*32;failed='GrevMind did not answer: URLError'
        def chats(route):
            path=urlsplit(route.request.url).path
            if path=='/api/models':return route.fulfill(body=json.dumps([{'id':'grevmind','name':'GrevMind Auto','description':''},{'id':'grevmind-deep','name':'GrevMind Deep','description':''}]),content_type='application/json')
            if path=='/api/chats' and route.request.method=='POST':return route.fulfill(body=json.dumps({'id':chat_id}),content_type='application/json')
            if path.endswith('/send'):return route.fulfill(body=json.dumps({'error':failed})+'\n{"done":true}\n',content_type='application/x-ndjson')
            if path=='/api/chats/'+chat_id:return route.fulfill(body=json.dumps([{'role':'user','content':'Think hard','complete':True,'model':'grevmind-deep'}]),content_type='application/json')
            if path.endswith('/live'):return route.fulfill(status=204,body='')
            route.fulfill(body='[]',content_type='application/json')
        self.page.route('**/api/models',chats);self.page.route('**/api/chats**',chats)
        self.open('/chat');self.page.locator('#box').fill('Hello');self.page.locator('#box').press('Enter')
        # The final render used to wipe the error, leaving an empty reply.
        expect(self.page.locator('.msg.bot .note')).to_have_text(failed)
        self.page.goto('about:blank');self.open('/chat#'+chat_id);self.page.wait_for_timeout(200)
        self.assertEqual(self.page.locator('#modelName').inner_text(),'GrevMind Deep')
        self.assertEqual(self.errors,[])
    def test_code_turns_show_their_usage_and_panels_refresh_when_a_run_ends(self):
        self.usage_team=[{'id':'codex','name':'Codex','kind':'cloud','ready':True,'models':[],'usage':{'windows':[{'label':'5h','used':42,'resets_at':None}]}},
                         {'id':'claude','name':'Claude','kind':'cloud','ready':True,'models':[]},{'id':'local','name':'Local coder','kind':'local','ready':True,'models':[]}]
        events=[{'n':1,'type':'user','agent':'codex','text':'Make app.py','by':'grevmind','reason':'Opus is the favourite.','picker':{'name':'Sol 6.1','tokens':{'input_tokens':3000,'output_tokens':120}}},
                {'n':2,'type':'done','agent':'codex','ok':True,'seconds':5,'tokens':{'input_tokens':48200,'cached_input_tokens':40100,'output_tokens':1200},'allowance':[{'label':'5h','used':42,'change':2},{'label':'week','used':51,'change':None}]},
                {'n':3,'type':'done','agent':'claude','ok':True,'seconds':5,'tokens':{'input_tokens':10,'cache_read_input_tokens':9000,'cache_creation_input_tokens':500,'output_tokens':300},'allowance':[]},
                {'n':4,'type':'done','agent':'local','ok':True,'seconds':5,'tokens':{},'allowance':[]}]
        polls=[];agents=[]
        def project(route):
            path=urlsplit(route.request.url).path
            if path=='/api/code/agents':agents.append(1);return route.fulfill(body=json.dumps(self.usage_team),content_type='application/json')
            if path.endswith('/events'):
                polls.append(1);busy=len(polls)==1
                if len(polls)>2:return route.fulfill(status=503,body='{}')
                return route.fulfill(body=json.dumps({'events':[],'handoff':'','running':{'agent':'codex','model':'','activity':'Thinking','started':0} if busy else None}),content_type='application/json')
            route.fulfill(body=json.dumps({'name':'Demo','brief':'','handoff':'','running':None,'events':events}),content_type='application/json')
        self.page.route('**/api/code/projects/demo**',project);self.page.route('**/api/code/agents',project)
        for width in [1440,390]:
            with self.subTest(width=width):
                polls.clear();agents.clear();self.page.goto('about:blank');self.open('/code#demo',width)
                lines=self.page.locator('.done .spend')
                expect(lines).to_have_count(3)
                self.assertEqual(lines.nth(0).inner_text(),'48.2k tokens in (40.1k cached) · 1.2k out · 5-hour +2% (now 42%) · weekly change not known (now 51%)')
                self.assertEqual(lines.nth(1).inner_text(),'9.5k tokens in (9.0k cached) · 300 out · allowance change not reported')
                self.assertEqual(lines.nth(2).inner_text(),'Tokens not reported · free, no allowance')
                self.assertIn('Picking used Sol 6.1: 3.0k tokens in · 120 out',self.page.locator('.route').inner_text())
                # The run that was going when the page opened finishes: the panels refresh at once, not up to a minute later.
                self.page.wait_for_timeout(600);self.assertGreaterEqual(len(polls),2);self.assertGreaterEqual(len(agents),2)
                self.page.screenshot(path=str(ROOT.parent/'runtime'/('code-usage-%d.png'%width)))
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
        self.assertEqual(self.errors,[])
    def test_code_attachments_upload_send_and_show(self):
        png=(ROOT/'assets'/'logo.png').read_bytes();uploads=[]
        self.usage_team=[{'id':'codex','name':'Codex','kind':'cloud','ready':True,'models':[{'id':'','name':'Default','efforts':[]}]}]
        def upload(route):
            name=urlsplit(route.request.url).query.split('name=')[1]
            if name=='huge.bin':return route.fulfill(status=400,body=json.dumps({'error':'Files can be up to 20 MB'}),content_type='application/json')
            uploads.append((name,len(route.request.post_data_buffer)))
            route.fulfill(body=json.dumps({'path':'.grevmind/uploads/20261030-070000-abc123-'+name,'name':name,'image':name.endswith('.png'),'size':1}),content_type='application/json')
        def image(route):route.fulfill(body=png,content_type='image/png')
        sent={'n':9,'type':'user','agent':'codex','text':'What is wrong here?','files':['.grevmind/uploads/20261030-070000-abc123-bug.png','.grevmind/uploads/20261030-070000-abc123-log.txt']}
        def project(route):route.fulfill(body=json.dumps({'name':'Demo','brief':'','handoff':'','running':None,'events':[sent]}),content_type='application/json')
        self.page.route('**/api/code/projects/demo/upload?name=*',upload);self.page.route('**/api/code/projects/demo/upload?path=*',image)
        self.page.route('**/api/code/projects/demo',project)
        for width in [1440,390]:
            with self.subTest(width=width):
                uploads.clear();self.posts.clear();self.page.goto('about:blank');self.open('/code#demo',width)
                # The message they went with: a thumbnail for the picture, a chip for the rest.
                thumb=self.page.locator('.msg.user .files img');expect(thumb).to_have_count(1)
                self.assertIn('upload?path=.grevmind%2Fuploads%2F20261030-070000-abc123-bug.png',thumb.get_attribute('src'))
                self.assertTrue(thumb.evaluate('i=>i.complete&&i.naturalWidth>0'));self.assertIn('log.txt',self.page.locator('.msg.user .files').inner_text())
                self.page.locator('#pick').set_input_files([{'name':'bug.png','mimeType':'image/png','buffer':png},{'name':'huge.bin','mimeType':'application/octet-stream','buffer':b'x'}])
                chips=self.page.locator('#files .file');expect(chips).to_have_count(2);expect(chips.nth(1)).to_contain_text('Files can be up to 20 MB')
                self.assertEqual(uploads,[('bug.png',len(png))])
                self.page.locator('#box').fill('Fix this');self.assertTrue(self.page.locator('#go').is_disabled())  # a failed upload has to go first
                chips.nth(1).locator('button').click();expect(chips).to_have_count(1);self.assertFalse(self.page.locator('#go').is_disabled())
                preview=chips.nth(0).locator('img');self.page.wait_for_timeout(200);self.assertTrue(preview.evaluate('i=>i.complete&&i.naturalWidth>0'))
                self.page.screenshot(path=str(ROOT.parent/'runtime'/('code-attach-%d.png'%width)))
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
                self.page.locator('#go').click();self.page.wait_for_timeout(200)
                run=[data for path,data in self.posts if path.endswith('/run')]
                self.assertEqual(run[-1]['files'],['.grevmind/uploads/20261030-070000-abc123-bug.png']);expect(self.page.locator('#files')).to_be_hidden()
        self.assertEqual(self.errors,[])
    def test_code_queues_messages_while_a_worker_runs(self):
        self.usage_team=[{'id':'codex','name':'Codex','kind':'cloud','ready':True,'models':[{'id':'','name':'Default','efforts':[]}]}]
        state={'items':[],'paused':False};sent=[]
        def project(route):
            path=urlsplit(route.request.url).path
            if path.endswith('/queue'):
                data=route.request.post_data_json;sent.append(data)
                if data['action']=='add':state['items'].append({'id':'q%d'%len(state['items']),'agent':data['agent'],'model':'','text':data['message'],'files':len(data['files'])})
                elif data['action']=='remove':state['items']=[i for i in state['items'] if i['id']!=data['id']]
                elif data['action']=='resume':state['paused']=False
                return route.fulfill(body=json.dumps(state),content_type='application/json')
            if path.endswith('/stop'):sent.append({'action':'stop'});return route.fulfill(body='{}',content_type='application/json')
            if path.endswith('/events'):return route.fulfill(status=503,body='{}')
            route.fulfill(body=json.dumps({'name':'Demo','brief':'','handoff':'','events':[],'queue':state,
                'running':{'agent':'codex','model':'','activity':'Thinking','started':0}}),content_type='application/json')
        self.page.route('**/api/code/projects/demo**',project)
        for width in [1440,390]:
            with self.subTest(width=width):
                state.update(items=[],paused=False);sent.clear();self.page.goto('about:blank');self.open('/code#demo',width)
                go=self.page.locator('#go');self.assertEqual(go.get_attribute('aria-label'),'Stop');expect(self.page.locator('#queue')).to_be_hidden()
                self.page.locator('#box').fill('Then add tests');self.assertEqual(go.get_attribute('aria-label'),'Queue message for when it finishes')
                self.page.locator('#box').press('Enter')
                expect(self.page.locator('#queue .qitem')).to_have_count(1);self.assertEqual(sent[-1]['action'],'add');self.assertEqual(sent[-1]['message'],'Then add tests')
                self.assertIn('1 message waiting',self.page.locator('#queue').inner_text());self.assertEqual(self.page.locator('#box').input_value(),'')
                self.assertEqual(go.get_attribute('aria-label'),'Stop')  # empty box: the button stops the run again
                go.click();self.assertEqual(sent[-1],{'action':'stop'})
                # Paused after a stop: Grev decides what happens next.
                state['paused']=True;self.page.locator('#box').fill('And docs');self.page.locator('#box').press('Enter')
                expect(self.page.locator('#queue .qitem')).to_have_count(2);self.assertIn('paused',self.page.locator('#queue .qhead').inner_text())
                self.page.screenshot(path=str(ROOT.parent/'runtime'/('code-queue-%d.png'%width)))
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
                self.page.get_by_role('button',name='Send next').click();self.assertEqual(sent[-1]['action'],'resume')
                expect(self.page.locator('#queue .qhead')).not_to_contain_text('paused')
                self.page.locator('#queue .qitem').first.get_by_role('button').click();self.assertEqual(sent[-1],{'action':'remove','id':'q0'})
                expect(self.page.locator('#queue .qitem')).to_have_count(1)
        self.assertEqual(self.errors,[])
    def test_corrupt_storage_and_escape_cancel(self):
        self.open('/chat');self.page.evaluate("localStorage.setItem('gm-ui-layout-v1-/chat-desktop','{bad')")
        self.page.reload();self.arrange('Main panels');self.page.keyboard.press('Escape')
        self.assertFalse(self.page.locator('.gm-layout-bar').is_visible());self.assertEqual(self.errors,[])

if __name__=='__main__':unittest.main()
