"""Original native UI on loopback HTTPS; never targets a public deployment."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'docs/review/lab';BASE='https://localhost:8144'
PASSWORD=Path('/workspace/.thoth-lab-test-secrets/password').read_text().strip()
PROFILE='crypto_ob_strength_1h_volatility5m'
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--no-proxy-server'])
 ctx=browser.new_context(ignore_https_errors=True,viewport={'width':1440,'height':1000})
 page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(BASE+'/');expect(page.locator('#login')).to_be_visible()
 page.locator('#password').fill(PASSWORD);page.locator('#login button').click()
 expect(page.locator('#strategyLogic')).to_be_attached(timeout=20000)
 assert page.locator('#activationPhrase').count()==0
 assert page.locator('#strategySelect').count()==0  # No customer Studio shell.
 assert page.title().startswith('THOTH Lab')
 page.wait_for_function("() => typeof lv!=='undefined' && lv && lv.config",timeout=20000)
 if page.evaluate('lv.entries'):
  page.locator('#pause').click();page.wait_for_function('() => !lv.entries')
 cookie=next(c for c in ctx.cookies() if c['name']=='thoth_session');assert cookie['secure'] and cookie['httpOnly']
 expect(page.locator('#chartStatus')).to_contain_text('Bybit public market data',timeout=20000)
 def request(path,method='GET',body=None):
  return page.evaluate('''async ({path,method,body})=>{const r=await fetch(path,{method,headers:{'Content-Type':'application/json'},body:body===null?undefined:JSON.stringify(body)});return {status:r.status,data:await r.json()}}''',dict(path=path,method=method,body=body))
 assert request('/api/live')['data']['equity']==250
 h=request('/healthz')['data'];assert h['execution']=='simulated-only' and not h['real_orders_enabled'] and not h['payments_enabled']
 page.goto(BASE+'/#settings');expect(page.locator('#strategyLogic')).to_be_visible()
 count=page.locator('#strategyLogic option').count();assert count==34,count
 page.locator('#strategyLogic').select_option(PROFILE);expect(page.locator('#stop_dollars')).to_have_value('1')
 page.locator('#stop_dollars').fill('.75');page.locator('#max_positions').fill('3');expect(page.locator('#dedicated')).not_to_be_visible()
 if page.locator('#settings button.primary').is_enabled():page.locator('#settings button.primary').click()
 page.wait_for_function("() => typeof lv!=='undefined' && lv.config.strategy==='crypto_ob_strength_1h_volatility5m' && lv.config.stop_dollars===.75")
 page.reload();expect(page.locator('#strategyLogic')).to_have_value(PROFILE);expect(page.locator('#stop_dollars')).to_have_value('0.75')
 save_button=page.locator('#settings button.primary')
 expect(save_button).to_be_disabled()
 expect(page.locator('#saveSymbols')).to_be_disabled()
 choices=page.locator('#coins label.symbol-choice')
 choice=choices.first
 coin=choice.locator('span').inner_text();before_route=page.url;was_selected=choice.locator('input').is_checked()
 choice.locator('span').click()
 assert page.get_by_role('checkbox',name='Allow '+coin+' to trade',exact=True).is_checked()!=was_selected
 assert page.url==before_route
 expect(save_button).to_be_enabled();expect(page.locator('#saveSymbols')).to_be_enabled()
 page.locator('#saveSymbols').click()
 expect(save_button).to_have_text('Settings & coins saved',timeout=20000);expect(save_button).to_be_disabled();expect(page.locator('#saveSymbols')).to_be_disabled()
 assert (coin in request('/api/live')['data']['config']['symbols'])!=was_selected
 # A failed save must retain the draft and remain available for retry.
 page.locator('#stop_dollars').fill('.8')
 page.route('**/api/live/settings',lambda route:route.fulfill(status=409,json={'detail':'Fixture save rejection'}))
 save_button.click();expect(page.locator('#message')).to_contain_text('Fixture save rejection')
 expect(save_button).to_be_enabled();assert request('/api/live')['data']['config']['stop_dollars']==.75
 page.unroute('**/api/live/settings')
 save_button.click();expect(save_button).to_have_text('Settings & coins saved',timeout=20000);expect(save_button).to_be_disabled()
 page.locator('#stop_dollars').fill('.75');save_button.click();expect(save_button).to_have_text('Settings & coins saved',timeout=20000);expect(save_button).to_be_disabled()
 page.screenshot(path=str(OUT/'native-lab-desktop.png'),full_page=True)
 page.goto(BASE+'/#positions');page.locator('#start').click();expect(page.locator('#liveDialog')).not_to_be_visible()
 page.wait_for_function('() => lv.entries===true',timeout=20000)
 expect(page.locator('#pause')).to_be_enabled(timeout=15000)
 assert request('/api/live')['data']['entries']
 ready=request('/api/readiness')['data'];assert ready['live_ready'] is False and ready['real_orders_enabled'] is False
 page.locator('#pause').click();page.wait_for_function('() => !lv.entries');expect(page.locator('#start')).to_be_enabled()
 assert not request('/api/live')['data']['entries']
 expect(page.locator('#resetDailyAllowance')).to_be_enabled(timeout=15000)
 page.locator('#resetDailyAllowance').click()
 reset_dialog=page.get_by_role('dialog',name='Reset daily allowance',exact=True)
 expect(reset_dialog).to_be_visible()
 expect(reset_dialog).to_contain_text('New baseline:')
 reset_dialog.get_by_role('button',name='Confirm reset',exact=True).click()
 expect(reset_dialog).not_to_be_visible(timeout=15000)
 page.wait_for_function("() => lv.daily_allowance_resets?.length > 0 || lv.reason?.includes('Daily allowance manually reset')")
 saved=request('/api/live')['data'];assert not saved['entries'] and not saved['risk']['daily_stop']
 assert request('/api/public/fed-calendar')['data']['status']=='current'
 assert request('/api/phone-alerts')['status']==200
 assert h['fed_calendar_enabled'] and h['phone_push_enabled']
 other=browser.new_context(ignore_https_errors=True,viewport={'width':390,'height':844});q=other.new_page()
 q.goto(BASE+'/');q.locator('#password').fill(PASSWORD);q.locator('#login button').click()
 expect(q.locator('#strategyLogic')).to_be_attached(timeout=20000)
 q.goto(BASE+'/#settings');expect(q.locator('#strategyLogic')).to_have_value(PROFILE)
 expect(q.locator('#stop_dollars')).to_have_value('0.75')
 assert q.evaluate('document.documentElement.scrollWidth <= innerWidth')
 q.screenshot(path=str(OUT/'native-lab-mobile.png'),full_page=True)
 assert request('/api/logout','POST',{})['status']==200
 assert page.request.get(BASE+'/api/live').status==401
 page.goto(BASE+'/');expect(page.locator('#login')).to_be_visible()
 assert not errors,errors
 (OUT/'browser-checks.json').write_text(json.dumps(dict(local_https=True,test_certificate_only=True,native_interface=True,customer_shell=False,public_feed_fixture=True,fed_enabled=True,phone_push_enabled=True,actual_push_delivery_tested=False,profiles=count,secure_cookie=True,settings_save_reload=True,button_only_activation=True,simulated_activation_pause=True,flat_daily_reset=True,no_account_acknowledgment=True,visible_initial_simulated_balance=True,single_click_coin_selection=True,saved_buttons_dimmed=True,failed_save_retry=True,second_browser_shared_settings=True,mobile_width=390,logout=True,errors=errors),indent=2)+'\n')
 browser.close()
print('PASS: original THOTH Lab UI, public-feed contract (fixture data), 34 grouped profiles, editable settings, simulated activation, mobile and logout')
