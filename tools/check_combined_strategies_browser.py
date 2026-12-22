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
OUT=ROOT/'docs/review/combined-strategies';OUT.mkdir(parents=True,exist_ok=True)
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
  page.select_option('#strategyLogic',VOL)
  expect(page.locator('#strategyLogic optgroup[label="Combined Strategies"] option[value="combined_ob1h_sma50200_30m"]')).to_have_text('OB Strength 1h + SMA 50/200 30m · 60 Hours/Week')
  expect(page.locator('#retainOpenPositions')).to_be_checked()
  expect(page.locator('#stop_dollars')).to_have_value('0.5')
  expect(page.locator('#coin_pnl_trailing_activation_dollars')).to_have_value('2')
  expect(page.locator('#strategyDescription')).to_contain_text('60 New York hours/week')
  expect(page.locator('#strategyTf').locator('..')).to_contain_text('Signal timeframes')
  expect(page.locator('#strategyTf option:checked')).to_have_text('OB 1h + SMA 30m')
  page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.getElementById('message').textContent.startsWith('Settings saved')")
  assert service.state['config']['strategy']==VOL and service.state['config']['retain_open_positions']
  assert service.state['config']['position_value']==50 and service.state['config']['max_positions']==10
  assert service.state['config']['stop_dollars']==.5
  page.locator('#stop_dollars').fill('0.75')
  with page.expect_response(lambda response:'/api/live/settings' in response.url and response.request.method=='PUT'):
   page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.getElementById('message').textContent.startsWith('Settings saved')")
  assert service.state['config']['stop_dollars']==.75
  # An actual checkbox edit and a risk edit are one explicit save.
  page.get_by_role('checkbox',name='Allow SOLUSDT to trade',exact=True).uncheck()
  page.locator('#position_value').fill('75')
  assert 'SOLUSDT' in service.state['config']['symbols'] # draft only
  expect(page.locator('#saveSymbols')).to_have_text('Save settings & coins')
  with page.expect_response(lambda response:'/api/live/settings' in response.url and response.request.method=='PUT'):
   page.locator('#saveSymbols').click()
  expect(page.locator('#saveSymbols')).to_be_disabled()
  assert 'SOLUSDT' not in service.state['config']['symbols']
  assert len(service.state['config']['symbols'])==49
  assert service.state['config']['position_value']==75
  page.reload()
  expect(page.get_by_role('checkbox',name='Allow SOLUSDT to trade',exact=True)).not_to_be_checked()
  expect(page.locator('#position_value')).to_have_value('75')
  # Excluded coins remain available to add back; select-all is still draft only.
  page.get_by_role('checkbox',name='Allow SOLUSDT to trade',exact=True).check()
  assert len(service.state['config']['symbols'])==49
  page.locator('#clearSymbols').click()
  page.locator('#selectAllCoins').click()
  assert len(page.evaluate('formDraft.symbols'))==50
  assert len(service.state['config']['symbols'])==49
  with page.expect_response(lambda response:'/api/live/settings' in response.url and response.request.method=='PUT'):
   page.locator('#settings button.primary').click()
  expect(page.locator('#saveSymbols')).to_be_disabled()
  assert len(service.state['config']['symbols'])==50
  # Saved form must stay clean and Enable must open the confirmation dialog.
  assert page.evaluate('dirty') is False
  expect(page.locator('#saveSymbols')).to_be_disabled()
  page.locator('#start').click()
  expect(page.locator('#liveDialog')).to_be_visible()
  page.evaluate("document.getElementById('liveDialog').close()")
  assert not service.state['entries'] # opening the dialog never activates orders
  assert service.state['owned']['ETHUSDT']['stop_dollars']==owner['stop_dollars']
  assert service.state['owned']['ETHUSDT']['link']==owner['link']
  assert service.state['owned']['ETHUSDT']['management_config']['strategy']==ALL
  assert exchange.active==positions and len(exchange.orders)==1 and not service.state['entries']
  page.screenshot(path=str(OUT/'desktop-settings.png'),full_page=True)
  page.goto(f'http://127.0.0.1:{port}/#positions');expect(page.locator('.retained-strategy')).to_contain_text('Original exit strategy retained')
  page.screenshot(path=str(OUT/'desktop-positions.png'),full_page=True)
  page.set_viewport_size({'width':390,'height':844});page.goto(f'http://127.0.0.1:{port}/#settings')
  expect(page.locator('#retainOpenPositions')).to_be_checked()
  page.screenshot(path=str(OUT/'mobile-settings.png'),full_page=True)
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  page.set_viewport_size({'width':320,'height':740})
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  page.reload();expect(page.locator('#stop_dollars')).to_have_value('0.75')
  assert page.evaluate('dirty') is False
  expect(page.locator('#saveSymbols')).to_be_disabled()
  expect(page.locator('#trailingMethod')).to_have_value('dollars')
  page.select_option('#strategyLogic','sr_breakout')
  expect(page.locator('#sma_enabled')).to_be_enabled()
  expect(page.locator('#strategyTf').locator('..')).to_contain_text('Strategy timeframe')
  expect(page.locator('#strategyTf option[value="60"]')).to_have_text('1 hour')
  page.select_option('#strategyLogic',VOL)
  expect(page.locator('#stop_dollars')).to_have_value('0.5')
  expect(page.locator('#trailingMethod')).to_have_value('dollars')
  assert service.state['config']['stop_dollars']==.75 # reselection is draft only
  assert page.evaluate('dirty') is True
  page.locator('#start').click()
  expect(page.locator('#liveDialog')).not_to_be_visible()
  expect(page.locator('#symbolSaveMessage')).to_contain_text('Save your strategy and trading symbols before activation.')
  assert not errors,errors
  browser.close()
 (OUT/'browser-checks.json').write_text(json.dumps(dict(fake_exchange_only=True,original_application_live_disabled=True,viewports=[1440,390,320],group_and_60h_label=True,editable_defaults_save_reload=True,reselect_defaults_draft_only=True,saved_form_clean=True,individual_coin_edits=True,subset_save_reload=True,deselected_coins_remain_available=True,select_all_draft_only=True,save_settings_and_coins_together=True,combined_timeframe_label=True,enable_opens_confirmation_without_saving_again=True,saved_switch_with_open_position=True,original_strategy_pinned=True,exchange_position_unchanged=True,orders_before=1,orders_after=len(exchange.orders),entries_paused=True,errors=errors),indent=2)+'\n')
 print('PASS: Combined Strategies group, 60h label, editable defaults and protected strategy handover; desktop/mobile; private fake exchange')
finally:
 server.should_exit=True;thread.join(timeout=10);module.live=original;folder.cleanup()
 assert not original.snapshot()['enabled_on_server']
