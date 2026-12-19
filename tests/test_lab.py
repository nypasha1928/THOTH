"""Lab boundary tests use clean child processes; native app tests stay separate."""
import os,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class LabTests(unittest.TestCase):
 def test_public_feed_does_not_fall_back_to_synthetic_data(self):
  from thoth import lab_market
  from unittest.mock import patch
  lab_market._rows.cache_clear()
  with patch.object(lab_market._PUBLIC,'candles',side_effect=OSError('fixture outage')):
   with self.assertRaises(OSError):lab_market.rows('ETHUSDT','60')
 def run_lab(self,code,extra=None,directory=None):
  with tempfile.TemporaryDirectory() as tmp:
   env={k:v for k,v in os.environ.items() if not k.startswith('THOTH_')}
   env.update(PYTHONPATH=str(ROOT),THOTH_LAB_HOST='lab.example.test',THOTH_LAB_PASSWORD='lab-fixture-password-only',THOTH_LAB_DATA=directory or tmp)
   env.update(extra or {})
   prefix="from tools.lab_fixtures import install; install()\n"
   return subprocess.run([sys.executable,'-c',prefix+code],env=env,cwd=ROOT,capture_output=True,text=True,timeout=30)
 def test_simulated_balance_and_activation_need_no_account_acknowledgment(self):
  p=self.run_lab("""
from thoth.lab import app
from fastapi.testclient import TestClient
c=TestClient(app,base_url='https://lab.example.test')
assert c.post('/api/login',json={'password':'lab-fixture-password-only'}).status_code==200
state=c.get('/api/live').json()
assert state['equity']==250 and state['simulated_balance']==250
assert not state['entries'] and state['config']['dedicated_account']
config=dict(state['config'],dedicated_account=False)
r=c.put('/api/live/settings',json=config);assert r.status_code==200,r.text
assert r.json()['config']['dedicated_account']
r=c.post('/api/live/activate',json={'confirmation':'ENABLE SIMULATED ORDERS'})
assert r.status_code==200,r.text
assert r.json()['entries'] and not r.json()['real_orders_enabled']
assert c.post('/api/live/pause').status_code==200
""")
  self.assertEqual(p.returncode,0,p.stderr)
 def test_no_native_auth_config_or_execution_flags_accepted(self):
  for key,value in [('THOTH_BYBIT_LIVE_KEY','fixture-forbidden'),('THOTH_DB','/app/data/live.sqlite'),('THOTH_PUBLIC_HOST','app.thothtrade.com'),('THOTH_ENABLE_LIVE','1'),('THOTH_ENABLE_TESTNET','1'),('THOTH_ALLOW_UNVERIFIED_LIVE','1')]:
   with self.subTest(key=key):
    p=self.run_lab('import thoth.lab',extra={key:value})
    self.assertNotEqual(p.returncode,0);self.assertIn('forbidden',p.stderr.lower())
 def test_host_password_and_foreign_directory_fail_closed(self):
  for extra in ({'THOTH_LAB_HOST':'app.thothtrade.com'},{'THOTH_LAB_PASSWORD':''},{'THOTH_LAB_DATA':'/app/data'},{'THOTH_LAB_HOST':'https://lab.example.test'}):
   p=self.run_lab('import thoth.lab',extra=extra);self.assertNotEqual(p.returncode,0)
  with tempfile.TemporaryDirectory() as d:
   Path(d,'live.sqlite').write_bytes(b'do-not-touch')
   p=self.run_lab('import thoth.lab',directory=d)
   self.assertNotEqual(p.returncode,0);self.assertIn('nonempty',p.stderr)
   self.assertEqual(Path(d,'live.sqlite').read_bytes(),b'do-not-touch')
 def test_auth_health_features_and_blocked_real_transport(self):
  p=self.run_lab('''
from thoth.lab import app
from fastapi.testclient import TestClient
from thoth import app as native
import socket
c=TestClient(app,base_url='https://lab.example.test',follow_redirects=False)
h=c.get('/healthz').json();assert h['execution']=='simulated-only' and not h['real_orders_enabled'] and not h['payments_enabled']
assert c.get('/api/live').status_code==401
r=c.post('/api/login',json={'password':'lab-fixture-password-only'});assert r.status_code==200,r.text
assert 'Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie']
s=c.get('/api/live').json();assert s['lab'] and not s['real_orders_enabled'] and not s['entries']
html=c.get('/').text;assert 'THOTH LAB' in html and 'strategyLogic' in html and 'strategySelect' not in html
chart=c.get('/api/chart/ETHUSDT?interval=60').json();assert chart['data_source']=='public_exchange' and 'Bybit public' in chart['source']
ready=c.get('/api/readiness').json();assert ready['live_ready'] is False and ready['real_orders_enabled'] is False
from thoth.bybit_testnet import TestnetClient
calls=[]
def transport(*a,**kw):calls.append(1);raise AssertionError('Real account transport attempted')
real=TestnetClient('fixture','fixture',armed=True,transport=transport)
for method,path,private in [('POST','/v5/order/create',True),('POST','/v5/order/create',False),('GET','/v5/account/wallet-balance',True),('GET','/v5/order/realtime',False)]:
 try:real.request(method,path,{},private=private)
 except RuntimeError as e:assert 'blocked' in str(e)
 else:raise AssertionError('Real account operation escaped')
assert not calls
native.fed_calendar.update();assert native.fed_calendar.snapshot()['status']=='current'
assert 'delivery_restricted' not in native.phone_alerts.status()
assert native.phone_alerts.sender.__self__ is native.phone_alerts
assert c.post('/api/logout').status_code==200 and c.get('/api/live').status_code==401
print('PASS')
''')
  self.assertEqual(p.returncode,0,p.stderr+p.stdout)
 def test_native_fed_and_opt_in_push_delivery_with_mocked_sender(self):
  p=self.run_lab("""
from thoth.lab import app
from thoth import app as native
from thoth.push_notifications import encode
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from types import SimpleNamespace
from unittest.mock import patch
native.fed_calendar.update()
assert native.fed_calendar.snapshot()['status']=='current'
key=ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
sub={'endpoint':'https://fcm.googleapis.com/fcm/send/LAB-FIXTURE-ONLY','keys':{'p256dh':encode(key),'auth':encode(b'x'*16)}}
push=native.phone_alerts;push.register(sub);push.test(sub)
sent=[]
def accepted(value,payload):sent.append(payload);return SimpleNamespace(status_code=201)
base=type(push).__mro__[1]
with patch.object(base,'_send',side_effect=accepted):push.deliver()
assert len(sent)==1 and 'THOTH Lab' in sent[0]['title']
assert push.status()['devices'][0]['status']=='accepted'
print('PASS: native Fed parser/cache and opted-in mocked push delivery')
""")
  self.assertEqual(p.returncode,0,p.stderr+p.stdout)
 def test_native_entries_protection_close_and_persistence(self):
  p=self.run_lab('''
from thoth.lab import app
from thoth import app as native
from thoth.models import TestnetSettings,Settings
from thoth import lab_runtime
import time
s=native.live
cfg=TestnetSettings(strategy='sr_breakout',symbols=['ETHUSDT','BTCUSDT'],dedicated_account=True,position_value=50,stop_dollars=1,daily_loss_pct=90)
s.configure(cfg);s.activate('ENABLE SIMULATED ORDERS')
signals=Settings(**cfg.model_dump(exclude={'margin_mode','dedicated_account'})).model_dump()
for sym in cfg.symbols:
 s.apply_signals(signals,{sym:dict(time=time.time()-120,mark=100,signal=None)})
 s.apply_signals(signals,{sym:dict(time=time.time()-60,mark=100,signal='Long')})
for _ in range(3):s.monitor()
assert len(s.snapshot()['positions'])==2,(s.snapshot()['reason'],s.snapshot()['events'][-5:])
assert all(o['protection_confirmed'] for o in s.state['owned'].values())
assert isinstance(s.snapshot()['execution'],list)
assert all('LIVE entries' not in e['message'] for e in s.snapshot()['events'])
s.pause()
# Scoped close must leave the other owned simulated position open.
other=s.state['owned']['BTCUSDT']['link']
s.close_position('ETHUSDT',s.state['owned']['ETHUSDT']['link'])
for _ in range(3):s.monitor()
assert [p['symbol'] for p in s.snapshot()['positions']]==['BTCUSDT']
assert s.history()['total']==1
from thoth.lab_exchange import LabExchange
s.stop();lab_runtime._EXCHANGE=LabExchange(lab_runtime._DIRECTORY/'simulator.sqlite')
restarted=lab_runtime.LabSupervisor(s.path)
restarted.start()
try:
 assert not restarted.snapshot()['entries']
 assert restarted.state['owned']['BTCUSDT']['link']==other
finally:restarted.stop()
print('PASS: protected fills, scoped close, history and recovery')
''')
  self.assertEqual(p.returncode,0,p.stderr+p.stdout)
