"""Original dashboard acceptance: live off, no credentials, fixture public candles."""
from pathlib import Path
import sys,socket,threading,time
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'tests'),str(ROOT)]
import _environment
import thoth.app as module
from thoth.volatility_display import VolatilityDisplay
from thoth.ob_volatility import STRATEGY
from playwright.sync_api import sync_playwright,expect
import uvicorn
def rows(symbol,interval='5',**kw):
 step={'1':60,'5':300,'15':900,'30':1800,'60':3600,'240':14400,'D':86400}.get(interval,60);end=int(time.time())//step*step
 return [dict(time=end-(500-i)*step,open=100.,high=101.,low=99.,close=100.,volume=10.) for i in range(500)]
module.candles=rows;module.quote=lambda symbol,environment='live':dict(symbol=symbol,price=100,observed_at=time.time(),server_time=time.time(),exchange_clock_offset=0)
module.volatility_display=VolatilityDisplay(fetch=rows)
module.fed_calendar.snapshot=lambda:dict(status='unavailable',next_release=None,last_release=None,decision=None)
assert not module.live.snapshot()['enabled_on_server']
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
  page.goto(f'http://127.0.0.1:{port}/#settings');page.wait_for_selector('#trailingMethod')
  page.select_option('#strategyLogic',STRATEGY)
  expect(page.locator('#stop_dollars')).to_have_value('1')
  assert page.locator('#strategyTf').input_value()=='60'
  assert page.locator('#position_value').input_value()=='50';assert page.locator('#max_positions').input_value()=='10'
  assert page.locator('#trailingMethod').input_value()=='dollars'
  assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='2'
  assert page.locator('#coin_pnl_trailing_drop_dollars').input_value()=='0.1'
  expect(page.locator('#strategyDescription')).to_contain_text('All 168 weekly hours')
  assert page.locator('#obVolatilityControls').count()==0
  page.locator('#stop_dollars').fill('1.5');page.locator('#position_value').fill('75');page.locator('#max_positions').fill('3')
  page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.getElementById('message').textContent.startsWith('Settings saved')")
  saved=module.live.snapshot()['config'];assert len(saved['symbols'])==50;assert saved['strategy']==STRATEGY and saved['stop_dollars']==1.5 and saved['position_value']==75
  page.reload();expect(page.locator('#stop_dollars')).to_have_value('1.5')
  # A fresh selection loads this profile's default values into the draft again.
  page.select_option('#strategyLogic','sr_breakout');page.select_option('#strategyLogic',STRATEGY)
  expect(page.locator('#stop_dollars')).to_have_value('1')
  assert module.live.snapshot()['config']==saved
  opened=datetime(2026,12,11,12,tzinfo=ZoneInfo('America/New_York')).timestamp()
  with patch.object(module.live,'clock',return_value=opened+3605):
   module.live._signal_decision('ETHUSDT','fixture alert',dict(time=opened,signal='Long'))
  page.goto(f'http://127.0.0.1:{port}/#alerts')
  row=page.locator('#signalAlertRows tr').filter(has_text='ETHUSDT')
  expect(row.locator('td').first).to_contain_text('1:00')
  expect(row.locator('td').first).not_to_contain_text('12:00')
  page.goto(f'http://127.0.0.1:{port}/#settings')
  page.wait_for_selector('#trailingMethod')
  page.set_viewport_size({'width':390,'height':844})
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  assert not errors,errors
  browser.close()
 after=module.live.snapshot();assert not after['enabled_on_server'] and not after['entries'] and not after['management']
 print('PASS original dashboard: preset, dollar trailing, full-week copy, edited save/reload, reselect, desktop/mobile; live off')
finally:
 server.should_exit=True;thread.join(timeout=10)
