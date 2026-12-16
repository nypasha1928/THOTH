"""Original dashboard acceptance: live off, no credentials, fixture public candles."""
from pathlib import Path
import sys,socket,threading,time,json
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'tests'),str(ROOT)]
import _environment
import thoth.app as module
from thoth.volatility_display import VolatilityDisplay
from thoth.ob_volatility import STRATEGY
from playwright.sync_api import sync_playwright,expect
import uvicorn
OUT=ROOT/'docs/review/ob-volatility';OUT.mkdir(parents=True,exist_ok=True)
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
  assert page.locator('#ob_volatility_filter_enabled').is_checked();assert page.locator('#ob_volatility_schedule_enabled').is_checked()
  page.screenshot(path=str(OUT/'original-defaults-desktop.png'),full_page=True)
  page.locator('#stop_dollars').fill('1.5');page.locator('#position_value').fill('75');page.locator('#max_positions').fill('3')
  page.locator('#ob_volatility_schedule_enabled').uncheck();page.locator('#saveSymbols').click()
  page.wait_for_function("() => document.getElementById('message').textContent.startsWith('Settings saved')")
  saved=module.live.snapshot()['config'];assert len(saved['symbols'])==50;assert saved['strategy']==STRATEGY and saved['stop_dollars']==1.5 and saved['position_value']==75 and not saved['ob_volatility_schedule_enabled']
  page.reload();expect(page.locator('#stop_dollars')).to_have_value('1.5')
  assert not page.locator('#ob_volatility_schedule_enabled').is_checked()
  # A fresh selection loads this profile's default values into the draft again.
  page.select_option('#strategyLogic','sr_breakout');page.select_option('#strategyLogic',STRATEGY)
  expect(page.locator('#stop_dollars')).to_have_value('1')
  assert module.live.snapshot()['config']==saved
  page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(OUT/'original-defaults-mobile.png'),full_page=True)
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  assert not errors,errors
  browser.close()
 after=module.live.snapshot();assert not after['enabled_on_server'] and not after['entries'] and not after['management']
 (OUT/'browser-checks.json').write_text(json.dumps(dict(original_live_disabled=True,defaults=True,edited_save_reload=True,reselect_defaults=True,viewports=[1440,390],browser_errors=errors),indent=2)+'\n')
 print('PASS original dashboard: preset, dollar trailing, gates, edited save/reload, reselect, desktop/mobile; live off')
finally:
 server.should_exit=True;thread.join(timeout=10)
