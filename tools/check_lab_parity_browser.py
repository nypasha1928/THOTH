"""Self-contained HTTPS Lab parity check; generated public-data fixtures, no real orders."""
import json,os,socket,subprocess,sys,tempfile,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/review/lab-parity';OUT.mkdir(parents=True,exist_ok=True)
PROFILE='combined_ob_sma_72h_cake_ena'
PASSWORD='lab-parity-browser-fixture-only'
errors=[];server=None
with tempfile.TemporaryDirectory(prefix='thoth-lab-parity-') as tmp:
 directory=Path(tmp);data=directory/'data';cert=directory/'cert.pem';key=directory/'key.pem'
 subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(key),'-out',str(cert),'-days','1','-subj','/CN=lab.example.test'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 base=f'https://lab.example.test:{port}'
 env={k:v for k,v in os.environ.items() if not k.startswith('THOTH_')}
 env.update(THOTH_LAB_HOST='lab.example.test',THOTH_LAB_DATA=str(data),THOTH_LAB_PASSWORD=PASSWORD,PYTHONPATH=str(ROOT))
 log=(directory/'server.log').open('w')
 def start():
  p=subprocess.Popen([sys.executable,'-m','uvicorn','tools.lab_fixture_server:app','--host','127.0.0.1','--port',str(port),'--lifespan','off','--ssl-certfile',str(cert),'--ssl-keyfile',str(key),'--log-level','warning'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
  for _ in range(200):
   if p.poll() is not None:raise AssertionError((directory/'server.log').read_text()[-3000:])
   try:
    with socket.create_connection(('127.0.0.1',port),timeout=.1):return p
   except OSError:time.sleep(.05)
  p.terminate();p.wait();raise AssertionError('Local Lab server did not start')
 try:
  server=start()
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--no-proxy-server','--host-resolver-rules=MAP lab.example.test 127.0.0.1'])
   ctx=browser.new_context(ignore_https_errors=True,viewport={'width':1440,'height':1000});page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
   def login():
    page.goto(base+'/#settings');page.locator('#password').fill(PASSWORD);page.locator('#login button').click();page.wait_for_selector('#trailingMethod',state='attached');page.goto(base+'/#settings');page.wait_for_selector('#trailingMethod')
   def request(path):
    r=page.evaluate("async path=>{const r=await fetch(path);return {status:r.status,data:await r.json()}}",path)
    assert r['status']==200,(path,r['status'],r['data']);return r['data']
   login();assert page.title().startswith('THOTH Lab')
   cookie=next(c for c in ctx.cookies() if c['name']=='thoth_session');assert cookie['secure'] and cookie['httpOnly']
   h=request('/healthz');assert h['execution']=='simulated-only' and h['chart_data']==h['strategy_data']=='public_exchange'
   assert not h['real_orders_enabled'] and not h['payments_enabled'] and h['fed_calendar_enabled'] and h['phone_push_enabled']
   s=request('/api/live');assert s['equity']==250 and s['config']['dedicated_account'] and not s['entries']
   page.goto(base+'/#settings');page.select_option('#strategyLogic',PROFILE)
   assert page.locator('#strategyLogic option').count()==34
   assert page.locator('#strategyTf').input_value()=='60'
   assert page.locator('#coin_pnl_trailing_activation_dollars').input_value()=='1'
   assert page.locator('#hybrid72AllWeekSymbols').input_value()=='CAKEUSDT, ENAUSDT'
   page.locator('#stop_dollars').fill('.75');page.locator('#hybrid72AllWeekSymbols').fill('CAKEUSDT')
   page.get_by_role('checkbox',name='Allow ETHUSDT to trade',exact=True).uncheck()
   page.locator('#saveSymbols').click();page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
   cfg=request('/api/live')['config'];assert cfg['strategy']==PROFILE and cfg['stop_dollars']==.75 and cfg['hybrid72_all_week_symbols']==['CAKEUSDT'] and 'ETHUSDT' not in cfg['symbols']
   page.reload();page.wait_for_selector('#hybrid72AllWeekSymbols',state='visible')
   expect(page.locator('#saveSymbols')).to_be_disabled();assert page.locator('#hybrid72AllWeekSymbols').input_value()=='CAKEUSDT'
   page.select_option('#trailingMethod','atr');page.locator('#coin_atr_multiplier').fill('3')
   page.locator('#saveSymbols').click();page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
   assert request('/api/live')['config']['coin_pnl_trailing_action']=='atr'
   page.locator('#start').click();page.wait_for_function('() => lv.entries===true')
   assert not page.locator('#liveDialog').is_visible() and page.locator('#activationPhrase').count()==0
   assert not request('/api/readiness')['live_ready']
   page.locator('#pause').click();page.wait_for_function('() => !lv.entries')
   page.select_option('#strategyLogic','combined_sma_trend_15m');assert page.locator('#strategyTf').input_value()=='15'
   page.locator('#saveSymbols').click();page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
   page.locator('#openEntryProfileChart').click();assert page.locator('#tf').input_value()=='15'
   page.wait_for_function('() => chartRows.length>1');assert page.evaluate('chartRows[1].time-chartRows[0].time')==900
   page.goto(base+'/#settings');page.select_option('#strategyLogic',PROFILE)
   page.locator('#stop_dollars').fill('.75');page.locator('#hybrid72AllWeekSymbols').fill('CAKEUSDT')
   page.select_option('#trailingMethod','atr');page.locator('#coin_atr_multiplier').fill('3')
   page.locator('#saveSymbols').click();page.wait_for_function("() => document.querySelector('#message').textContent.startsWith('Settings saved')")
   palette={}
   for route in ['chart','positions','history','analysis','comparison','alerts','settings','security']:
    page.locator('.page-nav a[href="#'+route+'"]').click();page.wait_for_function('(r)=>document.body.dataset.activePage===r',arg=route)
    page.wait_for_timeout(220)
    palette[route]=page.evaluate('getComputedStyle(document.body).backgroundColor');assert page.title().startswith('THOTH Lab')
   assert len(set(palette.values()))==8
   for width in [1440,390,320]:
    page.set_viewport_size({'width':width,'height':1000 if width==1440 else 844});page.goto(base+'/#settings')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=str(OUT/f'settings-{width}.png'),full_page=True)
   assert request('/api/public/fed-calendar')['status']=='current'
   request('/api/phone-alerts')
   before=request('/api/live');assert not before['entries']
   server.terminate();server.wait(timeout=20);server=start()
   # Restart deliberately requires signing in again; same password and saved state.
   login();page.goto(base+'/#settings');page.wait_for_selector('#hybrid72AllWeekSymbols',state='visible')
   saved=request('/api/live');assert saved['config']['strategy']==PROFILE and saved['config']['stop_dollars']==.75
   assert saved['config']['hybrid72_all_week_symbols']==['CAKEUSDT'] and saved['config']['coin_pnl_trailing_action']=='atr'
   assert saved['equity']==before['equity']==250 and not saved['entries'] and not saved['real_orders_enabled']
   assert not errors,errors
   browser.close()
  (OUT/'browser-checks.json').write_text(json.dumps(dict(local_https=True,fixture_public_data=True,real_orders=False,live_ready=False,payments=False,secure_cookie=True,simulated_balance=250,button_only_activation=True,editable_mixed_profile=True,selected_coins_persist=True,atr_option=True,chart15m=True,page_colors=palette,viewports=[1440,390,320],fed_enabled=True,phone_push_enabled=True,delivery_mocked=True,restart_state_preserved=True,relogin_after_restart=True,errors=errors),indent=2))
  print('PASS: Lab HTTPS/auth, simulated-only transport, mixed/15m profiles, ATR,8page colors,320px,start/pause without acknowledgment,save/reload/restart,Fed/push contract')
 finally:
  if server and server.poll() is None:server.terminate();server.wait(timeout=20)
  log.close()
