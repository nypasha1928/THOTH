"""Original dashboard handover against a private fake exchange, never production."""
import json,socket,sys,tempfile,threading,time
from copy import deepcopy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'tests'),str(ROOT)]
import _environment
import thoth.app as module
from thoth.production import ProductionSupervisor
from thoth.models import TestnetSettings
from thoth.crypto_ob_all50 import STRATEGY as ALL
from thoth.combined_ob_sma import STRATEGY as VOL
from thoth.volatility_display import VolatilityDisplay
from test_testnet import Exchange
from test_crypto_ob_all50 import context
from playwright.sync_api import sync_playwright,expect
import uvicorn
OUT=ROOT/'docs/review/three-combined-profiles';OUT.mkdir(parents=True,exist_ok=True)
original=module.live;assert not original.snapshot()['enabled_on_server']
folder=tempfile.TemporaryDirectory();now=[1791993605.]
class FakeExchange(Exchange):
 BASE='https://api.bybit.com'
 def request(self,method,path,params,private=False):
  result=super().request(method,path,params,private)
  if path=='/v5/user/query-api':result['ips']=['203.0.113.1']
  return result
exchange=FakeExchange(lambda:now[0])
service=ProductionSupervisor(Path(folder.name)/'fixture.sqlite',enabled=True,password_configured=True,allow_unverified=True,client_factory=lambda *a,**k:exchange,credentials=lambda:('fixture','fixture'),clock=lambda:now[0])
service.configure(TestnetSettings(strategy=ALL,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90))
service.activate(service.confirmation)
service._entry('ETHUSDT','Long',int(now[0])//3600*3600-3600,'browser-owner',TestnetSettings(**service.state['config']),context(now[0]))
link=next(iter(exchange.orders));exchange.fill(link);service.monitor();service.pause()
owner=deepcopy(service.state['owned']['ETHUSDT']);positions=deepcopy(exchange.active);module.live=service

def candles(symbol,interval='5'):
 step={'1':60,'5':300,'15':900,'30':1800,'60':3600,'240':14400,'D':86400}.get(interval,60);end=int(time.time())//step*step
 return [dict(time=end-(500-i)*step,open=100.,high=101.,low=99.,close=100.,volume=1.) for i in range(500)]
module.candles=candles;module.quote=lambda symbol,environment='live':dict(symbol=symbol,price=100,observed_at=time.time(),server_time=time.time(),exchange_clock_offset=0)
module.volatility_display=VolatilityDisplay(fetch=candles)
module.fed_calendar.snapshot=lambda:dict(status='unavailable',next_release=None,last_release=None,decision=None)
sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen();port=sock.getsockname()[1]
server=uvicorn.Server(uvicorn.Config(module.app,log_level='error',lifespan='off'));thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True);thread.start()
for _ in range(100):
 if server.started:break
 time.sleep(.05)
assert server.started
errors=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
  page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{port}/#settings');page.wait_for_selector('#retainOpenPositions')
  assert page.locator('#strategyLogic optgroup[label="Combined Strategies"] option').count()==5
  for strategy,tf in [('combined_sma_trend_30m','30'),('combined_sma_trend_15m','15'),('combined_sweep_choch_30m','30')]:
   before=service.state['config']['strategy']
   page.select_option('#strategyLogic',strategy)
   assert service.state['config']['strategy']==before
   expect(page.locator('#strategyTf')).to_have_value(tf)
   expect(page.locator('#stop_dollars')).to_have_value('0.5')
   expect(page.locator('#profile_schedule_enabled')).to_be_checked()
   expect(page.locator('#profile_slow')).to_have_value('200')
   expect(page.locator('#strategyDescription')).to_contain_text('60 New York entry hours/week')
   page.locator('#saveSymbols').click()
   page.wait_for_function("() => document.getElementById('message').textContent.startsWith('Settings saved')")
   assert service.state['config']['strategy']==strategy
   expect(page.locator('#saveSymbols')).to_be_disabled()
   assert page.evaluate('dirty') is False
   expect(page.locator('#openEntryProfileChart')).to_have_text('Open '+tf+'m setup chart')
   page.locator('#openEntryProfileChart').click()
   expect(page.locator('#tf')).to_have_value(tf)
   page.wait_for_function("() => chartRows.length > 0")
   assert page.evaluate('chartRows[1].time-chartRows[0].time')==int(tf)*60
   assert service.state['config']['timeframe']==tf and not service.state['entries']
   page.goto(f'http://127.0.0.1:{port}/#settings')
   page.locator('#stop_dollars').fill('0.75')
   page.get_by_role('checkbox',name='Allow SOLUSDT to trade',exact=True).uncheck()
   key='pivot_bars' if 'sweep' in strategy else 'fast'
   page.locator('#profile_'+key).fill('4' if key=='pivot_bars' else '40')
   page.select_option('#strategyTf','60')
   page.locator('#saveSymbols').click()
   page.wait_for_function("() => document.getElementById('message').textContent.startsWith('Settings saved')")
   assert service.state['config']['stop_dollars']==.75
   assert 'SOLUSDT' not in service.state['config']['symbols']
   assert service.state['config']['timeframe']=='60'
   assert service.state['config']['entry_profile'][key]==(4 if key=='pivot_bars' else 40)
   page.reload();page.wait_for_selector('#restoreEntryProfile')
   expect(page.locator('#stop_dollars')).to_have_value('0.75')
   expect(page.locator('#strategyTf')).to_have_value('60')
   expect(page.locator('#saveSymbols')).to_be_disabled()
   page.locator('#start').click();expect(page.locator('#liveDialog')).to_be_visible()
   page.evaluate("document.getElementById('liveDialog').close()")
   assert not service.state['entries']
   page.locator('#restoreEntryProfile').click()
   expect(page.locator('#strategyTf')).to_have_value(tf)
   assert service.state['config']['timeframe']=='60'
   assert page.evaluate('dirty') is True
   page.screenshot(path=str(OUT/(strategy+'.png')),full_page=True)
  assert exchange.active==positions and len(exchange.orders)==1
  assert service.state['owned']['ETHUSDT']['management_config']['strategy']==ALL
  for width in [390,320]:
   page.set_viewport_size({'width':width,'height':844})
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  page.screenshot(path=str(OUT/'mobile-settings.png'),full_page=True)
  page.select_option('#strategyLogic','sr_breakout')
  expect(page.locator('#sma_enabled')).to_be_enabled()
  page.select_option('#strategyLogic',VOL)
  expect(page.locator('#strategyTf option:checked')).to_have_text('OB 1h + SMA 30m')
  assert not errors,errors
  browser.close()
 (OUT/'browser-checks.json').write_text(json.dumps(dict(profiles=3,viewports=[1440,390,320],setup_chart_shortcut=True,editable_defaults=True,atomic_coin_and_settings_save=True,reload_persistence=True,restore_defaults_draft_only=True,original_position_unchanged=True,real_orders=False,errors=errors),indent=2)+'\n')
 print('PASS: three editable profiles; atomic save/reload; preserved position; desktop/mobile')
finally:
 server.should_exit=True;thread.join(timeout=10);module.live=original;folder.cleanup()
 assert not original.snapshot()['enabled_on_server']
