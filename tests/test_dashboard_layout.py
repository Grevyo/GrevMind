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
    def test_chat_cloud_mode_colours_check_button_and_usage(self):
        chat_id='c'*32;saved=[{'role':'user','content':'Best pizza?','complete':True,'model':'grevmind-cloud'},
            {'role':'assistant','content':'Pineapple is elite.\n\n---\n*Model: ChatGPT · Sol 6.1 · GrevMind Cloud*','complete':True,'model':'grevmind-cloud:codex'}]
        self.usage_team=[{'id':'codex','name':'Codex','kind':'cloud','ready':True,'usage':{'windows':[{'label':'5h','used':30,'resets_at':None}]}},
                         {'id':'claude','name':'Claude','kind':'cloud','ready':True,'usage':{'windows':[{'label':'week','used':60,'resets_at':None}]}}]
        checks=[]
        def chats(route):
            path=urlsplit(route.request.url).path
            if path=='/api/models':return route.fulfill(body=json.dumps([{'id':'grevmind','name':'GrevMind Auto','description':''},{'id':'grevmind-cloud','name':'GrevMind Cloud','description':'ChatGPT answers first; Claude checks it when you ask'}]),content_type='application/json')
            if path=='/api/chats':return route.fulfill(body=json.dumps([{'id':chat_id,'title':'Best pizza?','updated':1,'model':'grevmind-cloud','folder':None,'archived':False,'pinned':False}]),content_type='application/json')
            if path.endswith('/live'):return route.fulfill(status=204,body='')
            if path.endswith('/check'):
                checks.append(route.request.method)
                saved.append({'role':'assistant','content':'Actually, margherita.','complete':True,'model':'grevmind-cloud:claude'})
                return route.fulfill(body='{"text":"Actually, "}\n{"text":"margherita."}\n{"done":true}\n',content_type='application/x-ndjson')
            route.fulfill(body=json.dumps(saved),content_type='application/json')
        self.page.route('**/api/models',chats);self.page.route('**/api/chats**',chats)
        for width in [1440,390]:
            with self.subTest(width=width):
                del saved[2:];checks.clear()
                self.page.goto('about:blank');self.open('/chat#'+chat_id,width);self.page.wait_for_timeout(200)
                self.assertEqual(self.page.locator('#modelName').inner_text(),'GrevMind Cloud')
                self.assertIn('ChatGPT',self.page.locator('#foot').inner_text())
                chatgpt=self.page.locator('.msg[data-agent="codex"]')
                self.assertIn('ChatGPT',chatgpt.locator('.who').inner_text());self.assertIn('ChatGPT · Sol 6.1',chatgpt.locator('.meta').inner_text())
                self.assertEqual(chatgpt.locator('.bubble').evaluate('e=>getComputedStyle(e).borderLeftColor'),'rgb(16, 185, 129)')
                # Both allowance cards, the same component as Code, named as in the chat.
                cards=self.page.locator('#cloudUsage .gm-allowance');expect(cards).to_have_count(2)
                self.assertEqual(cards.nth(0).get_attribute('data-agent'),'codex');self.assertIn('ChatGPT',cards.nth(0).inner_text());self.assertIn('Claude',cards.nth(1).inner_text())
                self.assertEqual(checks,[])  # Claude never runs by itself
                button=self.page.get_by_role('button',name='Have Claude check this');expect(button).to_be_visible()
                self.page.wait_for_timeout(300);self.page.screenshot(path=str(ROOT.parent/'runtime'/('chat-cloud-offer-%d.png'%width)));button.click()
                claude=self.page.locator('.msg[data-agent="claude"]');expect(claude).to_contain_text('Actually, margherita.')
                self.assertEqual(checks,['POST']);self.assertIn('Claude',claude.locator('.who b').inner_text())
                self.assertEqual(claude.locator('.bubble').evaluate('e=>getComputedStyle(e).borderLeftColor'),'rgb(224, 122, 80)')
                expect(button).to_have_count(0)  # one check per answer
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),width)
                self.page.wait_for_timeout(300);self.page.screenshot(path=str(ROOT.parent/'runtime'/('chat-cloud-%d.png'%width)))
                # Back to local GrevMind: no cards, and the Zima-only promise returns.
                self.page.locator('#modelBtn').click();self.page.locator('.opt[data-id="grevmind"]').click()
                expect(self.page.locator('#cloudUsage')).to_be_hidden();self.assertIn('entirely on your Zima',self.page.locator('#foot').inner_text())
        self.assertEqual(self.errors,[])
    def test_chat_cloud_error_is_shown_and_not_offered_to_claude(self):
        chat_id='d'*32;limit="ChatGPT did not give an answer: You’ve hit your usage limit. Try again at 1:03 AM."
        def chats(route):
            path=urlsplit(route.request.url).path
            if path=='/api/models':return route.fulfill(body=json.dumps([{'id':'grevmind','name':'GrevMind Auto','description':''},{'id':'grevmind-cloud','name':'GrevMind Cloud','description':''}]),content_type='application/json')
            if path=='/api/chats' and route.request.method=='POST':return route.fulfill(body=json.dumps({'id':chat_id}),content_type='application/json')
            if path.endswith('/send'):return route.fulfill(body=json.dumps({'error':limit})+'\n{"done":true}\n',content_type='application/x-ndjson')
            route.fulfill(body='[]',content_type='application/json')
        self.page.route('**/api/models',chats);self.page.route('**/api/chats**',chats)
        self.open('/chat');self.page.locator('#modelBtn').click();self.page.locator('.opt[data-id="grevmind-cloud"]').click()
        self.page.locator('#box').fill('Best pizza?');self.page.locator('#box').press('Enter')
        reply=self.page.locator('.msg[data-agent="codex"]');expect(reply.locator('.note')).to_have_text(limit)
        self.page.wait_for_timeout(200)
        self.assertEqual(self.page.get_by_role('button',name='Have Claude check this').count(),0)
        self.assertEqual(self.errors,[])
    def test_corrupt_storage_and_escape_cancel(self):
        self.open('/chat');self.page.evaluate("localStorage.setItem('gm-ui-layout-v1-/chat-desktop','{bad')")
        self.page.reload();self.arrange('Main panels');self.page.keyboard.press('Escape')
        self.assertFalse(self.page.locator('.gm-layout-bar').is_visible());self.assertEqual(self.errors,[])

if __name__=='__main__':unittest.main()
