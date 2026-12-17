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
OUT=ROOT/'docs/review/trailing-meter';OUT.mkdir(parents=True,exist_ok=True)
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
from thoth.portfolio_trailing import new_state,advance
cases=[]
state=advance(new_state(),1.5,True,True,2,.1,1);cases.append(('waiting',state,75))
state=advance(state,2,True,True,2,.1,2);cases.append(('at_trigger',state,0))
state=advance(state,2.01,True,True,2,.1,3);cases.append(('above_trigger',state,0))
state=advance(state,1.96,True,True,2,.1,4);cases.append(('giveback',state,50))
state=advance(state,1.91,True,True,2,.1,5);cases.append(('closing',state,100))
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
  page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{port}/#positions');page.wait_for_function('() => !!window.THOTHPositionControls && typeof lv !== \"undefined\" && !!lv?.config')
  page.evaluate("""() => {
   const wrap=document.createElement('div');wrap.style.overflowX='auto';
   wrap.innerHTML='<table id="meterFixture"><caption>Display fixture only · no orders</caption><tbody id="fixtureRows"></tbody></table>';
   document.getElementById('page-positions').append(wrap);
   lv.config.coin_pnl_trailing_activation_dollars=5;
  }""")
  for name,state,expected in cases:
   result=page.evaluate("""({name,state}) => {
    const row=document.createElement('tr');row.id='fixture-'+name;
    for(let i=0;i<10;i++)row.append(document.createElement('td'));
    const p={symbol:'ETHUSDT',position_id:'fixture',trailing:{enabled:false},dollar_trailing:{enabled:true,activation:2,drop:.1},coin_pnl_trailing:state};
    window.THOTHPositionControls.enhanceRow(row,p);document.getElementById('fixtureRows').append(row);
    const meter=row.querySelector('progress');return {value:meter.value,label:meter.getAttribute('aria-label'),text:row.textContent};
   }""",dict(name=name,state=state))
   assert abs(result['value']-expected)<1e-6,(name,result)
   assert 'Activate +2 USDT' in result['text']
   if state['active']:assert 'Peak +' in result['text'] and 'Close floor' in result['text']
  assert 'giveback used' in result['label']
  page.locator('#meterFixture').screenshot(path=str(OUT/'desktop-meter.png'))
  page.set_viewport_size({'width':390,'height':844});page.locator('#meterFixture').screenshot(path=str(OUT/'mobile-meter.png'))
  assert not errors,errors
  browser.close()
 after=module.live.snapshot();assert not after['enabled_on_server'] and not after['entries'] and not after['management']
 (OUT/'checks.json').write_text(json.dumps(dict(cases=[name for name,_,_ in cases],viewports=[1440,390],server_state_authoritative=True,pinned_trigger_not_global=True,live_disabled=True,errors=errors),indent=2)+'\n')
 print('PASS: waiting, $2 inclusive activation, $2.01, active below trigger, giveback and closing; desktop/mobile; live off')
finally:
 server.should_exit=True;thread.join(timeout=10)
