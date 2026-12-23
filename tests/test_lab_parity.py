"""Merged original THOTH features through Lab's real simulated adapter, no network orders."""
import tempfile,unittest
from pathlib import Path
import test_lab as lab

class Parity(unittest.TestCase):
 run_lab=lab.LabTests.run_lab
 def test_assets_and_editable_hybrid_defaults(self):
  p=self.run_lab('''
from thoth.lab import app
from fastapi.testclient import TestClient
c=TestClient(app,base_url='https://lab.example.test')
assert c.post('/api/login',json={'password':'lab-fixture-password-only'}).status_code==200
h=c.get('/healthz').json();assert h['execution']=='simulated-only' and not h['real_orders_enabled'] and h['fed_calendar_enabled'] and h['phone_push_enabled']
s=c.get('/api/live').json();assert s['equity']==250 and not s['entries']
r=c.put('/api/live/settings',json={**s['config'],'strategy':'combined_ob_sma_72h_cake_ena','symbols':['ETHUSDT','CAKEUSDT','ENAUSDT']});assert r.status_code==200,r.text
cfg=r.json()['config'];assert cfg['max_positions']==10 and cfg['stop_dollars']==.5 and cfg['coin_pnl_trailing_activation_dollars']==1
r=c.put('/api/live/settings',json={**cfg,'stop_dollars':.75,'hybrid72_all_week_symbols':['CAKEUSDT'],'coin_pnl_trailing_action':'atr'});assert r.status_code==200,r.text
cfg=r.json()['config'];assert cfg['stop_dollars']==.75 and cfg['hybrid72_all_week_symbols']==['CAKEUSDT'] and cfg['coin_pnl_trailing_action']=='atr'
assert c.get('/page-themes.css').status_code==200
text=c.get('/pages.js').text;assert "document.title='THOTH Lab · '" in text
assert c.get('/strategy-catalog.js').status_code==200
r=c.post('/api/live/activate',json={'confirmation':'ENABLE SIMULATED ORDERS'});assert r.status_code==200,r.text
assert r.json()['entries'] and not r.json()['real_orders_enabled'];c.post('/api/live/pause')
''')
  self.assertEqual(p.returncode,0,p.stderr)
 def test_simulated_atr_protection_restart_and_retained_owner(self):
  with tempfile.TemporaryDirectory() as directory:
   first=self.run_lab('''
import json,time,os
from pathlib import Path
from unittest.mock import patch
from thoth import lab_market
marks=lab_market.public_marks();stamp=int(time.time())//1800*1800+5
with patch('time.time',return_value=stamp),patch.object(lab_market,'public_marks',side_effect=lambda:dict(marks)):
 from thoth.lab import app
 from thoth import app as native
 from thoth.models import TestnetSettings
 from thoth.combined_ob_sma import HYBRID,sma_signal
 from thoth.bybit_testnet import TestnetClient
 service=native.live
 service.configure(TestnetSettings(strategy=HYBRID,symbols=['ETHUSDT','CAKEUSDT'],daily_loss_pct=90,consecutive_losses=99))
 service.configure(TestnetSettings(**{**service.state['config'],'coin_pnl_trailing_action':'atr'}))
 cfg=TestnetSettings(**service.state['config']);service.activate(service.confirmation)
 closes=[101.]*150+[99.]*50+[1000.]
 boundary=int(stamp)//1800*1800
 rows=[dict(time=boundary-(201-i)*1800,close=v) for i,v in enumerate(closes)]
 proof={'combined':{**sma_signal(rows,stamp),'strategy':HYBRID,'symbol':'ETHUSDT'}}
 service._entry('ETHUSDT','Long',boundary,'lab-parity',cfg,proof);service.monitor()
 assert 'ETHUSDT' in service.state['owned'],service.snapshot()['events']
 owner=service.state['owned']['ETHUSDT'];link=owner['link'];before=float(service.client.s['active']['ETHUSDT']['stopLoss'])
 marks['ETHUSDT']*=1.04
 for _ in range(40):
  service.monitor()
  if float(service.client.s['active']['ETHUSDT']['stopLoss'])>before:break
  time.sleep(.025)
 owner=service.state['owned']['ETHUSDT'];assert owner['coin_pnl_trailing']['active'],owner
 assert owner['coin_trailing_config']['action']=='atr'
 assert float(service.client.s['active']['ETHUSDT']['stopLoss'])>before,owner
 service.pause();service.save();service.atr_feed.close()
 root=Path(os.environ['THOTH_LAB_DATA']);(root/'fixture-marks.json').write_text(json.dumps(marks));(root/'fixture-link.txt').write_text(link)
 try:TestnetClient('fixture','fixture').request('POST','/v5/order/create',{},private=True)
 except RuntimeError as e:assert 'blocked' in str(e)
 else:raise AssertionError('Real exchange transport must remain blocked')
''',directory=directory)
   self.assertEqual(first.returncode,0,first.stderr)
   second=self.run_lab('''
import json,os
from pathlib import Path
from unittest.mock import patch
from thoth import lab_market
root=Path(os.environ['THOTH_LAB_DATA']);marks=json.loads((root/'fixture-marks.json').read_text());link=(root/'fixture-link.txt').read_text()
with patch.object(lab_market,'public_marks',side_effect=lambda:dict(marks)):
 from thoth.lab import app
 from thoth import app as native
 from thoth.models import TestnetSettings
 from thoth.combined_ob_sma import STRATEGY,HYBRID
 service=native.live;service.activate(service.confirmation,recovery=True);service.monitor()
 assert not service.state['entries']
 owner=service.state['owned']['ETHUSDT'];assert owner['link']==link and owner['combined']['strategy']==HYBRID
 assert owner['coin_trailing_config']['action']=='atr' and owner['coin_pnl_trailing']['active']
 service.configure(TestnetSettings(**{**service.state['config'],'strategy':STRATEGY,'retain_open_positions':False}))
 owner=service.state['owned']['ETHUSDT'];assert owner['management_config']['strategy']==HYBRID and owner['link']==link
 assert not service.snapshot()['real_orders_enabled'] and service.snapshot()['execution_mode']=='simulated-only'
''',directory=directory)
   self.assertEqual(second.returncode,0,second.stderr)
