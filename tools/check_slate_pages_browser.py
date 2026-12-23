"""Functional UI checks against a private fake exchange, never a real account."""
import json,socket,sys,tempfile,threading,time
from copy import deepcopy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'tests'),str(ROOT)]
import _environment
import thoth.app as module
from thoth.production import ProductionSupervisor
from thoth.models import TestnetSettings,Settings
from thoth.position_controls import PositionTrailingEdit
from thoth.volatility_display import VolatilityDisplay
from test_testnet import Exchange
from playwright.sync_api import sync_playwright
import uvicorn

OUT=ROOT/'docs/review/slate-pages';OUT.mkdir(parents=True,exist_ok=True)
original_live=module.live;original_state=original_live.snapshot();assert not original_state['enabled_on_server']
folder=tempfile.TemporaryDirectory(prefix='thoth-fake-position-ui-');clock=[1792152000.]
class FakeExchange(Exchange):
    BASE='https://api.bybit.com'
    def request(self,method,path,params,private=False):
        result=super().request(method,path,params,private)
        if path=='/v5/user/query-api':result['ips']=['203.0.113.1']
        return result
exchange=FakeExchange(lambda:clock[0])
service=ProductionSupervisor(Path(folder.name)/'fixture.sqlite',enabled=True,password_configured=True,allow_unverified=True,
    client_factory=lambda *a,**kw:exchange,credentials=lambda:('fixture','fixture'),clock=lambda:clock[0])
config=TestnetSettings(dedicated_account=True,sma_exit_enabled=False,daily_loss_pct=50,coin_pnl_trailing_enabled=True,
    coin_pnl_trailing_activation_dollars=.5,coin_pnl_trailing_drop_dollars=.1)
service.configure(config)
for symbol in ['BTCUSDT','ETHUSDT']:
    service.activate('ENABLE LIVE ORDERS')
    cfg=Settings(**{k:v for k,v in service.snapshot()['config'].items() if k in Settings.model_fields}).model_dump()
    service.apply_signals(cfg,{symbol:dict(time=clock[0]-60,mark=100,signal=None)})
    clock[0]+=60;service.apply_signals(cfg,{symbol:dict(time=clock[0]-60,mark=100,signal='Long')})
    link=next(o['orderLinkId'] for o in exchange.orders.values() if not o['reduceOnly'] and o['symbol']==symbol)
    exchange.fill(link);service.monitor()
service.pause();module.live=service

def candles(symbol,interval='5'):
    step={'1':60,'5':300,'15':900,'30':1800,'60':3600,'240':14400,'D':86400}[interval];end=int(time.time())//step*step
    return [dict(time=end-(500-i)*step,open=100.,high=101.,low=99.,close=100.,volume=1.) for i in range(500)]
module.candles=candles;module.quote=lambda symbol,environment='live':dict(symbol=symbol,price=100,observed_at=time.time(),server_time=time.time(),exchange_clock_offset=0)
module.volatility_display=VolatilityDisplay(fetch=candles)
module.fed_calendar.snapshot=lambda:dict(status='unavailable',checked_at=None,next_release=None,last_release=None,decision=None)
sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen();port=sock.getsockname()[1]
server=uvicorn.Server(uvicorn.Config(module.app,log_level='error',lifespan='off'));thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True);thread.start()
for _ in range(100):
    if server.started:break
    time.sleep(.05)
assert server.started
from test_atr_dynamic import SyncFeed
service.atr_feed=SyncFeed()
def panel_capture(page,path):
    viewport=page.viewport_size
    if viewport['width']<=390:page.set_viewport_size({'width':viewport['width'],'height':1800})
    panel=page.locator('#unifiedTrailing');panel.evaluate("el=>el.scrollIntoView({block:'center'})")
    panel.screenshot(path=str(path))
    page.set_viewport_size(viewport)
errors=[];mutations=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
  page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
  page.on('request',lambda r:mutations.append(r.url) if r.method not in ('GET','HEAD','OPTIONS') else None)
  page.goto(f'http://127.0.0.1:{port}/#settings');page.wait_for_selector('#strategyCatalogNotice')
  page.wait_for_function("() => typeof formDraft!=='undefined' && formDraft!==null")
  catalog=json.loads((ROOT/'docs/review/hybrid72/strategy-catalog.json').read_text())
  assert page.locator('#strategyLogic optgroup').all_text_contents()
  assert page.locator('#strategyLogic optgroup').evaluate_all('(groups)=>groups.map(g=>g.label)')==[g[0] for g in catalog['groups']]
  for strategy in catalog['retired']:assert page.locator('#strategyLogic option[value="'+strategy+'"]').count()==0
  if page.locator('#strategyTf option[value="1"]').count():assert page.locator('#strategyTf option[value="1"]').evaluate('e=>e.disabled'),page.locator('#strategyTf').evaluate('e=>e.outerHTML')
  assert page.locator('#tf option[value="1"]').count()==1
  assert page.locator('#analysisStrategy option[value="ob_sr_hour_gate"]').count()==1
  assert page.locator('#analysisStrategy option[value="combined_ob_sma_72h_cake_ena"]').count()==1
  before=deepcopy(service.state['config']);active=deepcopy(exchange.active);calls=len(mutations);palette={}
  for route in ['chart','positions','history','analysis','comparison','alerts','settings','security']:
   link=page.locator('.page-nav a[href="#'+route+'"]');link.click()
   page.wait_for_function('(r)=>document.body.dataset.activePage===r',arg=route)
   assert link.get_attribute('aria-current')=='page'
   assert page.locator('[data-page]:visible').count()==1
   assert page.locator('#page-'+route).is_visible()
   assert page.title().startswith('THOTH · ')
   page.wait_for_timeout(220) # Settle the presentation-only color transition.
   palette[route]=page.evaluate('getComputedStyle(document.body).backgroundColor')
   if route=='positions':page.screenshot(path=str(OUT/'positions-preview.png'))
   if route in ['chart','positions','settings']:page.screenshot(path=str(OUT/f'{route}-desktop.png'),full_page=True)
  assert len(set(palette.values()))==8,palette
  assert len(mutations)==calls and service.state['config']==before and exchange.active==active
  # Native hash navigation, direct bookmarks, back and forward remain functional.
  page.locator('.page-nav a[href="#chart"]').click();page.locator('.page-nav a[href="#settings"]').click()
  page.go_back();page.wait_for_function("() => document.body.dataset.activePage==='chart'")
  page.go_forward();page.wait_for_function("() => document.body.dataset.activePage==='settings'")
  page.reload();page.wait_for_selector('#strategyCatalogNotice')
  page.wait_for_function("() => document.body.dataset.activePage==='settings'")
  page.locator('.page-nav a[href="#history"]').focus();page.keyboard.press('Enter')
  page.wait_for_function("() => document.body.dataset.activePage==='history'")
  page.emulate_media(reduced_motion='reduce')
  page.locator('.page-nav a[href="#settings"]').click()
  assert page.locator('.page-nav a[href="#settings"]').evaluate("e=>getComputedStyle(e).animationName")=='none'
  for width in [390,320]:
   page.set_viewport_size({'width':width,'height':844})
   for route in ['chart','positions','settings','security']:
    page.locator('.page-nav a[href="#'+route+'"]').click()
    page.wait_for_function('(r)=>document.body.dataset.activePage===r',arg=route)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,route,page.evaluate("[...document.querySelectorAll('main *')].filter(e=>e.getClientRects().length&&e.getBoundingClientRect().right>innerWidth+1).slice(0,8).map(e=>[e.tagName,e.id,e.className,e.getBoundingClientRect().right,e.parentElement.outerHTML.slice(0,600)])"))
    assert page.locator('.page-nav a[href="#'+route+'"]').bounding_box()['height']>=44
    if route=='settings':page.screenshot(path=str(OUT/f'settings-{width}.png'),full_page=True)
  # A saved retired profile remains visible/readable without being offered anew.
  service.configure(TestnetSettings(**{**service.state['config'],'strategy':'sr_rsi_volume_gate','retain_open_positions':True}))
  page.goto(f'http://127.0.0.1:{port}/#settings');page.reload();page.wait_for_selector('#strategyCatalogNotice')
  page.wait_for_function("() => document.querySelector('#strategyLogic').value==='sr_rsi_volume_gate'")
  assert page.locator('#strategyLogic option[value="sr_rsi_volume_gate"]').evaluate('e=>e.disabled')
  assert page.locator('#strategyTf option[value="1"]').evaluate('e=>e.disabled')
  assert page.locator('#strategyTf').input_value()=='1'
  assert not service.state['entries'] and exchange.active==active
  page.locator('#stop_dollars').fill('0.8');page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
  assert service.state['config']['strategy']=='sr_rsi_volume_gate' and service.state['config']['stop_dollars']==.8
  page.select_option('#strategyLogic','combined_ob_sma_72h_cake_ena')
  assert page.locator('#strategyTf').input_value()=='60'
  assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='1'
  page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
  page.reload();page.wait_for_selector('#strategyCatalogNotice')
  assert page.locator('#strategyLogic option[value="sr_rsi_volume_gate"]').count()==0
  assert not errors,errors
  assert exchange.active==active and not service.state['entries']
  browser.close()
 (OUT/'browser-checks.json').write_text(json.dumps(dict(fake_exchange_only=True,real_orders=False,viewports=[1440,390,320],palette=palette,grouped_strategies=True,retired_profiles_not_selectable=True,legacy_saved_settings_preserved=True,history_retained=True,chart1m_preserved=True,navigation_read_only=True,back_forward=True,direct_routes=True,keyboard=True,reduced_motion=True,protected_positions_preserved=True,errors=errors),indent=2))
 print('PASS: grouped choices, retired-profile compatibility,8page palettes,click/keyboard/back/forward,mobile,read-only navigation,protected positions')
finally:
 server.should_exit=True;thread.join(timeout=10);module.live=original_live;folder.cleanup()
 assert not original_live.snapshot()['enabled_on_server']
