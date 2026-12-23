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

OUT=ROOT/'docs/review/atr-dynamic-action';OUT.mkdir(parents=True,exist_ok=True)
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
    page=browser.new_page(viewport={'width':1440,'height':1000})
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('request',lambda r:mutations.append(r.url) if r.method not in ('GET','HEAD','OPTIONS') else None)
    page.goto(f'http://127.0.0.1:{port}/#settings');page.wait_for_selector('#trailingMethod')
    before=deepcopy(service.load()['owned']);page.select_option('#trailingMethod','atr')
    assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='1'
    assert page.locator('#coin_atr_period').input_value()=='14'
    assert page.locator('#coin_atr_multiplier').input_value()=='2.5'
    assert page.locator('#coin_atr_timeframe').input_value()=='1'
    assert not page.locator('#coin_pnl_trailing_drop_dollars').is_visible()
    assert service.state['config']['coin_pnl_trailing_action']=='fixed'
    page.locator('#coin_pnl_trailing_activation_dollars').fill('1.2')
    page.locator('#coin_atr_period').fill('20');page.locator('#coin_atr_multiplier').fill('3');page.select_option('#coin_atr_timeframe','5')
    page.locator('#saveSymbols').click()
    page.wait_for_function('() => document.querySelector("#message").textContent.startsWith("Settings saved")')
    assert service.state['config']['coin_pnl_trailing_action']=='atr'
    assert service.state['config']['coin_atr_period']==20
    assert service.state['config']['coin_atr_timeframe']=='5'
    assert service.state['config']['coin_pnl_trailing_activation_dollars']==1.2
    for symbol in before:assert service.load()['owned'][symbol]['coin_trailing_config']==before[symbol]['coin_trailing_config']
    page.reload();page.wait_for_selector('#trailingMethod')
    assert page.locator('#trailingMethod').input_value()=='atr'
    assert page.locator('#coin_atr_period').input_value()=='20'
    assert page.evaluate('dirty') is False
    assert page.locator('#saveSymbols').is_disabled()
    page.screenshot(path=str(OUT/'desktop-settings.png'),full_page=True)
    panel_capture(page,OUT/'desktop-trailing.png')
    page.goto(f'http://127.0.0.1:{port}/#positions');page.wait_for_selector('#positions tr')
    row=page.locator('#positions tr').filter(has_text='BTCUSDT');row.get_by_role('button',name='Edit',exact=True).click()
    page.select_option('#positionMethod','atr')
    assert page.locator('#positionActivationDollars').input_value()=='1'
    assert page.locator('#positionAtrPeriod').input_value()=='14'
    calls=len(mutations);page.locator('#positionActionSubmit').click()
    assert 'ATR Dynamic Action' in page.locator('#positionActionReview').inner_text()
    assert len(mutations)==calls
    page.screenshot(path=str(OUT/'position-review.png'))
    page.locator('#positionActionSubmit').click();page.wait_for_selector('#positionActionDialog',state='hidden')
    owner=service.load()['owned']['BTCUSDT'];assert owner['coin_trailing_config']['action']=='atr'
    assert owner['coin_trailing_config']['activation']==1
    assert owner['coin_trailing_config']['atr_timeframe']=='1'
    assert service.state['config']['coin_atr_period']==20
    assert service.load()['owned']['ETHUSDT']['coin_trailing_config']==before['ETHUSDT']['coin_trailing_config']
    exchange.prices['BTCUSDT']=102;service.monitor()
    exchange.prices['BTCUSDT']=102.4;service.monitor()
    stop=exchange.active['BTCUSDT']['stopLoss'];assert float(stop)==101.9
    page.reload();page.wait_for_selector('#positions tr')
    row=page.locator('#positions tr').filter(has_text='BTCUSDT')
    assert 'ATR' in row.inner_text() and '0.25 USDT' in row.inner_text()
    assert row.locator('progress[aria-label="Per-coin trailing giveback used"]').count()==1
    page.screenshot(path=str(OUT/'desktop-positions.png'),full_page=True)
    service.atr_feed.error='Fixture ATR outage; existing stop retained';exchange.prices['BTCUSDT']=103;service.monitor()
    page.reload();page.wait_for_selector('#positions tr')
    assert 'Fixture ATR outage' in page.locator('#positions tr').filter(has_text='BTCUSDT').inner_text()
    assert exchange.active['BTCUSDT']['stopLoss']==stop
    for width in [390,320]:
        page.set_viewport_size({'width':width,'height':844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.goto(f'http://127.0.0.1:{port}/#settings');page.wait_for_selector('#trailingMethod')
        assert page.locator('#trailingMethod').input_value()=='atr'
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(OUT/f'mobile-settings-{width}.png'),full_page=True)
        panel_capture(page,OUT/f'mobile-trailing-{width}.png')
        page.goto(f'http://127.0.0.1:{port}/#positions');page.wait_for_selector('#positions tr')
    page.goto(f'http://127.0.0.1:{port}/#settings');page.wait_for_selector('#trailingMethod')
    page.select_option('#strategyLogic','combined_sma_trend_15m')
    assert page.locator('#trailingMethod').input_value()=='dollars'
    page.select_option('#trailingMethod','atr')
    assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='1'
    page.locator('#restoreEntryProfile').click()
    assert page.locator('#trailingMethod').input_value()=='dollars'
    assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='2'
    assert service.state['config']['coin_pnl_trailing_action']=='atr'
    assert len(exchange.orders)==2 and len(exchange.active)==2 and not service.state['entries']
    assert not errors,errors
    browser.close()
 (OUT/'browser-checks.json').write_text(json.dumps(dict(fake_exchange_only=True,viewports=[1440,390,320],profile_defaults_reset_to_fixed=True,defaults_opt_in=True,default_activation=1,default_atr_period=14,default_atr_multiplier=2.5,default_atr_timeframe='1',editable_save_reload=True,existing_positions_preserved=True,one_position_reviewed_edit=True,atr_meter_visible=True,verified_stop_retained_on_outage=True,real_orders=False,errors=errors),indent=2)+'\n')
 print('PASS: ATR optional defaults, save/reload, reviewed position edit, meter, outage, desktop/mobile; private fake exchange')
finally:
 server.should_exit=True;thread.join(timeout=10);module.live=original_live;folder.cleanup()
 assert not original_live.snapshot()['enabled_on_server']
