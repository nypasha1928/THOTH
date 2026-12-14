"""Offline Chromium acceptance check. Ephemeral DB, live off, no credentials.

Requires Playwright and Chromium; never connects to a production server.
"""
import json
from pathlib import Path
import socket
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT)]
import _environment
import thoth.app as module
from thoth.volatility_display import VolatilityDisplay
import uvicorn
from playwright.sync_api import sync_playwright

OUT=ROOT/'docs/review/volatility'
OUT.mkdir(parents=True,exist_ok=True)


def rows(symbol,interval='5'):
    step={'1':60,'5':300,'15':900,'30':1800,'60':3600,'240':14400,'D':86400}[interval]
    end=int(time.time())//step*step
    result=[dict(time=end-(500-i)*step,open=100.,high=101.,low=99.,close=100.,volume=10.) for i in range(500)]
    if interval=='5':
        for row in result[-2:]:row.update(high=120.,low=80.)
    return result


def event_rows(symbol,release):
    return [dict(time=release-3600+i*300,open=100.,high=101.,low=99.,close=100.,volume=10.) for i in range(24)]


module.candles=rows
module.quote=lambda symbol,environment='live':dict(symbol=symbol,price=100,observed_at=time.time(),server_time=time.time(),exchange_clock_offset=0)
module.volatility_display=VolatilityDisplay(fetch=rows,fetch_event=event_rows)
now=int(time.time())//300*300
module.fed_calendar.snapshot=lambda:dict(status='current',checked_at=time.time(),calendar_url='https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm',next_release=now+1200,last_release=now-900,decision=dict(release=now-900,target_range='3-1/2 to 3-3/4%',url='https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm'))
before=module.live.snapshot()
assert not before['enabled_on_server'] and not before['entries'] and not before['management']
sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen();port=sock.getsockname()[1]
server=uvicorn.Server(uvicorn.Config(module.app,log_level='error',lifespan='off'))
thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True);thread.start()
for _ in range(100):
    if server.started:break
    time.sleep(.05)
assert server.started
errors=[];mutations=[]


def account_fixture(route):
    data=module.live.snapshot();data.update(management=True,last_monitor=time.time(),server_time=time.time(),monitor_error=None)
    data['positions']=[dict(symbol='ETHUSDT',side='Long',entry=100,qty=.5,mark=100,stop=99,pnl=0,stop_dollars=.5,opened_at=(now-3600)*1000)]
    route.fulfill(json=data)


def attach(page):
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('request',lambda request:mutations.append(request.url) if request.method not in ('GET','HEAD','OPTIONS') else None)
    page.route('**/api/live',account_fixture)


def navigate(page,target):
    page.evaluate('(id)=>{location.hash=id;window.dispatchEvent(new Event("hashchange"));}',target)


def prefs(page):return page.evaluate('JSON.parse(localStorage.getItem("thoth.volatility.v1")||"{}")')

try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
        context=browser.new_context(viewport={'width':1440,'height':1000})
        page=context.new_page();attach(page);page.goto(f'http://127.0.0.1:{port}/#chart')
        page.wait_for_selector('#chartVolatility .volatility-available')
        assert page.locator('#chartVolatility .volatility-label').inner_text()=='High volatility'
        assert page.locator('#chartVolatility [role=meter]').get_attribute('aria-valuenow')=='3'
        assert page.locator('#chartVolatility .gauge-high').evaluate('(e)=>getComputedStyle(e).stroke')=='rgb(211, 251, 166)'
        assert float(page.locator('#chartVolatility .gauge-needle').get_attribute('x2'))>110
        assert page.evaluate('() => document.querySelector(".account-stats").previousElementSibling.id==="smaDataStatus"')
        assert page.evaluate('() => document.querySelector(".account-stats").nextElementSibling.getAttribute("aria-label")==="Daily protection"')
        assert page.locator('#page-settings .trade-summary').count()==1
        assert page.evaluate('() => [...document.querySelectorAll(".trade-summary")].every(e=>e.closest("#page-settings"))')
        assert not page.locator('#chartVolatility small').is_visible()
        page.locator('#chartVolatility summary').click()
        assert page.locator('#chartVolatility small').is_visible()
        assert 'ATR14' in page.locator('#chartVolatility small').inner_text()
        assert 'Volatility analysis' in page.locator('#chartVolatility small').inner_text()
        assert page.locator('#chartVolatility .volatility-details-hint').inner_text()==''
        page.locator('#chartVolatility summary').press('Enter')
        assert not page.locator('#chartVolatility small').is_visible()
        assert page.locator('#fedDecision').inner_text().find('3-1/2 to 3-3/4%')>=0
        page.evaluate('() => scrollTo(0,0)');page.screenshot(path=str(OUT/'desktop-overview.png'));
        page.locator('.volatility-panel').first.scroll_into_view_if_needed();page.screenshot(path=str(OUT/'desktop-chart.png'))
        navigate(page,'positions');page.wait_for_selector('#positions .volatility-available')
        assert page.locator('#positions tr').count()==1
        page.locator('#positions summary').click()
        page.wait_for_timeout(100)
        assert page.url.endswith('#positions')
        page.evaluate('() => render()')
        assert page.locator('#positions details').evaluate('(e)=>e.open')
        assert page.locator('#positions small').is_visible()
        page.locator('#page-positions').scroll_into_view_if_needed();page.screenshot(path=str(OUT/'desktop-positions.png'))
        navigate(page,'alerts');assert page.locator('[data-volatility-pref]:checked').count()==0
        page.locator('[data-volatility-pref=position]').check();navigate(page,'positions')
        page.wait_for_function('() => JSON.parse(localStorage.getItem("thoth.volatility.v1")).alerts.length===1')
        navigate(page,'alerts');assert page.locator('#volatilityAlertHistory li').count()==1
        page.reload();page.wait_for_selector('[data-volatility-pref=position]:checked')
        navigate(page,'positions');page.wait_for_selector('#positions .volatility-available');navigate(page,'positions')
        assert len(prefs(page)['alerts'])==1,'high episode repeated after reload'
        # Reminder and recap remain independent opt-ins and persist locally.
        navigate(page,'alerts');page.locator('[data-volatility-pref=reminder]').check()
        navigate(page,'chart');page.locator('#fedRelease').fill(time.strftime('%Y-%m-%dT%H:%M',time.gmtime(now+1200)));page.locator('#fedRelease').dispatch_event('change')
        page.wait_for_function('() => JSON.parse(localStorage.getItem("thoth.volatility.v1")).alerts.length===2')
        navigate(page,'alerts');page.locator('[data-volatility-pref=recap]').check()
        navigate(page,'chart');page.locator('#fedRelease').fill(time.strftime('%Y-%m-%dT%H:%M',time.gmtime(now-900)));page.locator('#fedRelease').dispatch_event('change')
        page.wait_for_function('() => JSON.parse(localStorage.getItem("thoth.volatility.v1")).alerts.length===3')
        navigate(page,'chart');assert len(prefs(page)['alerts'])==3
        navigate(page,'alerts');page.locator('#volatilityAlertHistory').scroll_into_view_if_needed();page.screenshot(path=str(OUT/'desktop-alerts.png'))
        # Failure must remove current/green presentation rather than invent a reading.
        page.route('**/api/public/volatility/*',lambda route:route.fulfill(status=503,json={'detail':'fixture outage'}))
        page.goto(f'http://127.0.0.1:{port}/#chart');page.reload();page.wait_for_function('() => document.querySelector("#chartVolatility .volatility-label")?.textContent==="Unavailable"')
        assert page.locator('#chartVolatility .volatility-available').count()==0
        assert page.locator('#chartVolatility [role=meter]').count()==0
        assert page.locator('#chartVolatility .gauge-needle').get_attribute('visibility')=='hidden'
        # Same dial maps Low/Normal to distinct needle positions, never price direction.
        for status,level in [('low',1),('normal',2)]:
            def reading(route,request,status=status):
                if 'release=' in route.request.url:route.continue_()
                else:route.fulfill(json=dict(status=status,previous_status=status,atr_pct=.2,as_of=int(time.time())//300*300))
            page.route('**/api/public/volatility/*',reading)
            page.reload();page.wait_for_function('(status)=>document.querySelector("#chartVolatility .volatility-label")?.textContent===status',arg=status.capitalize()+' volatility')
            assert page.locator('#chartVolatility [role=meter]').get_attribute('aria-valuenow')==str(level)
            x=float(page.locator('#chartVolatility .gauge-needle').get_attribute('x2'))
            assert x<50 if status=='low' else abs(x-80)<.001
        for width in [390,320]:
            mobile=browser.new_context(viewport={'width':width,'height':844},is_mobile=True,has_touch=True)
            view=mobile.new_page();attach(view);view.goto(f'http://127.0.0.1:{port}/#chart')
            view.wait_for_selector('#chartVolatility .volatility-available')
            assert view.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),f'overflow at {width}'
            view.locator('.volatility-panel').first.scroll_into_view_if_needed()
            view.screenshot(path=str(OUT/f'mobile-chart-{width}.png'))
            navigate(view,'positions');view.wait_for_selector('#positions .volatility-available')
            assert view.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
            mobile.close()
        assert not errors,errors
        assert not mutations,mutations
        browser.close()
    after=module.live.snapshot()
    for key in ['config','positions','entries','management','closures']:assert before[key]==after[key],key
    assert not after['enabled_on_server']
    print('PASS: desktop/mobile320/390 dial states, keyboard/click details and refresh retention, readiness/totals/protection order, Settings-only saved symbols, Fed windows, opt-in alerts/dedupe/reload, unavailable data, no mutations or execution changes')
finally:
    server.should_exit=True;thread.join(timeout=10);sock.close()
