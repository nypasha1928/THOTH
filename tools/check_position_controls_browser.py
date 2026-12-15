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

OUT=ROOT/'docs/review/position-controls';OUT.mkdir(parents=True,exist_ok=True)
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
errors=[];mutations=[]
def attach(page):
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('request',lambda request:mutations.append(request.url) if request.method not in ('GET','HEAD','OPTIONS') else None)
def nav(page,target):page.evaluate('(id)=>{location.hash=id;window.dispatchEvent(new Event("hashchange"));}',target)
try:
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1440,'height':1000});attach(page);page.goto(f'http://127.0.0.1:{port}/#settings')
    page.wait_for_selector('#trailingMethod');assert page.locator('#trailingMethod').input_value()=='dollars'
    summary=page.locator('#page-settings>.trade-summary').bounding_box();assert summary['height']<150,summary
    original_owners=deepcopy(service.load()['owned']);page.select_option('#trailingMethod','percentage')
    assert page.locator('#percentageTrailingFields').is_visible();assert not page.locator('#dollarTrailingFields').is_visible()
    page.locator('#trailing_activation_pct').fill('10');page.locator('#saveSymbols').click()
    page.wait_for_function('() => document.querySelector("#message").textContent.startsWith("Settings saved")')
    assert page.locator('#trailingMethod').input_value()=='percentage'
    assert page.locator('#trailingBasis').count()==1
    for s,o in original_owners.items():assert service.load()['owned'][s]['coin_trailing_config']==o['coin_trailing_config']
    page.locator('.trade-summary').scroll_into_view_if_needed();page.screenshot(path=str(OUT/'desktop-settings.png'))
    nav(page,'positions');page.wait_for_selector('#positions tr')
    row=page.locator('#positions tr').filter(has_text='BTCUSDT');row.get_by_role('button',name='Close position',exact=True).click()
    assert 'BTCUSDT' in page.locator('#positionActionTitle').inner_text();page.locator('#positionActionCancel').click();assert len(exchange.active)==2
    row.get_by_role('button',name='Close position',exact=True).click();page.locator('#positionActionSubmit').click()
    page.wait_for_selector('#positionActionDialog',state='hidden')
    closes=[o for o in exchange.orders.values() if o['reduceOnly']];assert len(closes)==1 and closes[0]['symbol']=='BTCUSDT'
    exchange.fill(closes[0]['orderLinkId']);service.monitor();assert set(exchange.active)=={'ETHUSDT'}
    page.reload();page.wait_for_selector('#positions tr');assert page.locator('#positions tr').count()==1
    row=page.locator('#positions tr');row.get_by_role('button',name='Edit',exact=True).click()
    page.select_option('#positionMethod','percentage');page.locator('#positionActivationPct').fill('0');page.select_option('#positionActivationBasis','price');page.locator('#positionDistancePct').fill('.2')
    before_edits=sum('/trailing' in u for u in mutations);page.locator('#positionActionSubmit').click()
    assert 'Existing exchange stop retained' in page.locator('#positionActionReview').inner_text();assert sum('/trailing' in u for u in mutations)==before_edits
    page.screenshot(path=str(OUT/'desktop-trailing-review.png'))
    page.locator('#positionActivationPct').fill('.1');assert page.locator('#positionActionSubmit').inner_text()=='Review change'
    page.locator('#positionActionSubmit').click();cfg_before=deepcopy(service.snapshot()['config']);stop_before=exchange.active['ETHUSDT']['stopLoss'];page.locator('#positionActionSubmit').click()
    page.wait_for_selector('#positionActionDialog',state='hidden');owner=service.load()['owned']['ETHUSDT']
    assert owner['trailing']['enabled'] and not owner['coin_trailing_config']['enabled'];assert owner['trailing_revision']==1
    assert exchange.active['ETHUSDT']['stopLoss']==stop_before and cfg_before==service.snapshot()['config']
    assert 'Percentage' in page.locator('#positions tr').inner_text()
    # Concurrent edit invalidates the displayed review; no silent overwrite.
    page.locator('#positions tr').get_by_role('button',name='Edit',exact=True).click()
    service.edit_position_trailing('ETHUSDT',PositionTrailingEdit(position_id=owner['link'],revision=1,method='off'))
    page.locator('#positionActionSubmit').click();page.locator('#positionActionSubmit').click()
    page.wait_for_function('() => document.querySelector("#positionActionError").textContent.includes("changed")');page.locator('#positionActionCancel').click()
    page.reload();page.wait_for_selector('#positions tr');page.locator('#page-positions').scroll_into_view_if_needed();page.screenshot(path=str(OUT/'desktop-positions.png'))
    # No typed phrase, but the normal server-side preflight and risk checks run.
    page.locator('#start').scroll_into_view_if_needed();page.locator('#start').click();assert page.locator('#liveDialog').is_visible();assert page.locator('#livePhrase').count()==0
    page.locator('#activateLive').click();page.wait_for_selector('#liveDialog',state='hidden');assert service.snapshot()['entries'];page.locator('#pause').click()
    page.wait_for_function('() => document.querySelector("#start").disabled===false');assert not service.snapshot()['entries']
    for width in [390,320]:
        mobile=browser.new_context(viewport={'width':width,'height':844},is_mobile=True,has_touch=True);view=mobile.new_page();attach(view)
        view.goto(f'http://127.0.0.1:{port}/#settings');view.wait_for_selector('#trailingMethod');assert view.evaluate('() => document.documentElement.scrollWidth<=innerWidth+1')
        assert view.locator('.trade-summary').bounding_box()['height']<200
        view.locator('#unifiedTrailing').scroll_into_view_if_needed();view.screenshot(path=str(OUT/f'mobile-settings-{width}.png'))
        nav(view,'positions');view.locator('#positions tr').get_by_role('button',name='Edit',exact=True).click();assert view.locator('#positionActionDialog').is_visible()
        view.locator('#positionActionCancel').click();mobile.close()
    assert not errors,errors
    assert not any('/close-all' in u for u in mutations)
    assert set(exchange.active)=={'ETHUSDT'}
    browser.close()
 assert not original_live.snapshot()['enabled_on_server']
 for key in ['config','positions','entries','management','closures']:assert original_state[key]==original_live.snapshot()[key]
 print('PASS: desktop/mobile unified defaults, compact summary, saved-default preservation, one-position close/cancel, reviewed trailing edits/stale rejection, button activation with fixture preflight, no close-all or production-state changes')
finally:
 server.should_exit=True;thread.join(timeout=10);sock.close();module.live=original_live;folder.cleanup()
