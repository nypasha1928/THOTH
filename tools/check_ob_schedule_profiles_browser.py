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

OUT=ROOT/'docs/review/ob-schedule-profiles';OUT.mkdir(parents=True,exist_ok=True)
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
errors=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
  page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{port}/#settings');page.wait_for_selector('#strategyLogic')
  before=deepcopy(service.load()['owned']);active=deepcopy(exchange.active)
  page.select_option('#strategyLogic','combined_ob_sma_72h_cake_ena')
  assert service.state['config']['strategy']!='combined_ob_sma_72h_cake_ena'
  assert page.locator('#strategyTf').input_value()=='60' and page.locator('#strategyTf').is_disabled()
  assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='1'
  assert page.locator('#trailingMethod').input_value()=='dollars'
  assert page.locator('#hybrid72AllWeekSymbols').input_value()=='CAKEUSDT, ENAUSDT'
  assert '72 hours/week' in page.locator('#strategyDescription').inner_text()
  assert 'All-week coins' in page.locator('#hybrid72Exceptions').inner_text()
  page.get_by_role('checkbox',name='Allow SOLUSDT to trade',exact=True).uncheck()
  assert page.locator('#combined_sma_entries_enabled').count()==0
  assert page.locator('#strategyLogic option:checked').inner_text()=='OB Strength 1h · 72 Hours + CAKE/ENA All Week'
  assert page.evaluate('collect().combined_sma_entries_enabled') is False
  assert page.evaluate('collect().combined_ob_entries_enabled') is True
  page.locator('#stop_dollars').fill('0.75')
  page.locator('#hybrid72AllWeekSymbols').fill('CAKEUSDT')
  page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
  cfg=service.state['config'];assert cfg['strategy']=='combined_ob_sma_72h_cake_ena'
  assert cfg['hybrid72_all_week_symbols']==['CAKEUSDT'] and cfg['stop_dollars']==.75 and 'SOLUSDT' not in cfg['symbols']
  assert not service.state['entries'] and exchange.active==active
  for symbol,owner in before.items():
   assert service.state['owned'][symbol]['link']==owner['link']
   assert service.state['owned'][symbol]['coin_trailing_config']==owner['coin_trailing_config']
  page.reload();page.wait_for_selector('#hybrid72AllWeekSymbols',state='visible')
  assert page.locator('#hybrid72AllWeekSymbols').input_value()=='CAKEUSDT'
  assert page.locator('#saveSymbols').is_disabled() and page.evaluate('dirty') is False
  assert page.locator('#stop_dollars').input_value()=='0.75'
  assert service.state['config']['combined_sma_entries_enabled'] is False
  assert page.locator('#strategyTf option:checked').inner_text()=='OB 1h'
  # A persisted pre-update SMA-enabled account is staged for explicit OB-only save.
  service.configure(TestnetSettings(**{**service.state['config'],'combined_sma_entries_enabled':True}))
  page.reload();page.wait_for_selector('#hybrid72AllWeekSymbols',state='visible')
  assert service.state['config']['combined_sma_entries_enabled'] is True
  assert page.evaluate('dirty') is True
  assert page.evaluate('collect().combined_sma_entries_enabled') is False
  page.locator('#start').click()
  assert 'Save your strategy' in page.locator('#symbolSaveMessage').inner_text()
  page.locator('#saveSymbols').click()
  page.wait_for_function("() => !dirty && document.querySelector('#saveSymbols').disabled")
  assert service.state['config']['combined_sma_entries_enabled'] is False
  assert exchange.active==active
  page.wait_for_function("() => document.querySelector('#entryScheduleStatus').textContent.includes('72 hours/week')")
  page.select_option('#trailingMethod','atr')
  assert page.locator('#coin_atr_timeframe').input_value()=='1'
  page.locator('#coin_atr_multiplier').fill('3')
  page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
  assert service.state['config']['coin_pnl_trailing_action']=='atr' and service.state['config']['coin_atr_multiplier']==3
  page.reload();page.wait_for_selector('#hybrid72AllWeekSymbols',state='visible')
  assert page.locator('#trailingMethod').input_value()=='atr'
  for width in [1440,390,320]:
   page.set_viewport_size({'width':width,'height':1000 if width==1440 else 844})
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
   page.screenshot(path=str(OUT/f'settings-{width}.png'),full_page=True)
  response=page.request.get(f'http://127.0.0.1:{port}/api/chart/ETHUSDT?interval=30')
  assert response.ok and '72 New York entry hours/week' in response.json()['indicator_status']
  page.select_option('#strategyLogic','combined_ob1h_sma50200_30m')
  assert page.locator('#hybrid72Exceptions').is_hidden()
  assert 'SMA' not in page.locator('#strategyLogic option:checked').inner_text()
  assert page.evaluate('collect().combined_sma_entries_enabled') is False
  assert page.locator('#strategyLogic option[value=combined_sma_trend_30m]').evaluate("e=>e.parentElement.label").startswith('Moving')
  assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='2'
  assert page.locator('#trailingMethod').input_value()=='dollars'
  page.select_option('#strategyLogic','combined_sma_trend_30m')
  page.select_option('#profile_sma_entry_mode','pullback')
  page.locator('#profile_trend_filter_enabled').uncheck()
  page.locator('#saveSymbols').click()
  page.wait_for_timeout(1000)
  assert service.state['config']['entry_profile']['sma_entry_mode']=='pullback'
  assert service.state['config']['entry_profile']['trend_filter_enabled'] is False, page.locator('#message').inner_text()
  page.reload();page.wait_for_function("() => typeof formDraft !== 'undefined' && formDraft !== null")
  assert not errors,errors
  assert page.locator('#profile_trend_filter_enabled').is_visible(), (page.url,service.state['config']['strategy'],page.locator('#entryProfileSettings').count(),page.locator('#message').inner_text())
  assert page.locator('#profile_sma_entry_mode').input_value()=='pullback'
  assert not page.locator('#profile_trend_filter_enabled').is_checked()
  page.locator('#profile_trend_filter_enabled').check()
  page.locator('#saveSymbols').click()
  page.wait_for_function("() => !dirty && document.querySelector('#saveSymbols').disabled")
  assert service.state['config']['entry_profile']['trend_filter_enabled'] is True
  assert not errors,errors
  assert not service.state['entries'] and exchange.active==active
  browser.close()
 (OUT/'browser-checks.json').write_text(json.dumps(dict(fake_exchange_only=True,real_orders=False,viewports=[1440,390,320],defaults=True,editable_exceptions=True,coin_selection_preserved=True,save_reload=True,save_feedback=True,atr_optional=True,retained_positions=True,original_position_management_preserved=True,ob_only_selection=True,legacy_save_required=True,activation_blocked_until_save=True,sma_profiles_separate=True,optional_trend_filter=True,pullback_timing=True,errors=errors),indent=2))
 print('PASS: OB-only schedule labels and save/reload, separate SMA profiles, preserved positions, desktop/mobile')
finally:
 server.should_exit=True;thread.join(timeout=10);module.live=original_live;folder.cleanup()
 assert not original_live.snapshot()['enabled_on_server']
