import tempfile,unittest,time
from pathlib import Path
from thoth.lab_packets import CandlePackets
from thoth.models import Settings
from thoth.runner import Runner

class CandlePacketTests(unittest.TestCase):
    def test_roundtrip_error_and_cleanup(self):
        with tempfile.TemporaryDirectory() as root:
            with CandlePackets(root) as packets:
                rows=[dict(time=123,open=.12345678901234567,close=1.5)]
                packets['AUSDT']=rows
                self.assertEqual(packets['AUSDT'],rows)
                packets['BUSDT']=ValueError('public feed unavailable')
                self.assertIsInstance(packets['BUSDT'],Exception)
                self.assertEqual(str(packets['BUSDT']),'public feed unavailable')
                self.assertTrue(list(Path(root).iterdir()))
            self.assertFalse(list(Path(root).iterdir()))
            with self.assertRaises(RuntimeError):
                with CandlePackets(root):raise RuntimeError('interrupted scan')
            self.assertFalse(list(Path(root).iterdir()))

    def test_293_symbol_batch_matches_original_order_and_observations(self):
        with tempfile.TemporaryDirectory() as root:
            cfg=Settings(strategy='sr_sma_7_50',timeframe='60',symbols=[f'COIN{i}USDT' for i in range(293)],automatic_paper=True)
            outputs=[]
            for disk in (False,True):
                class Engine:
                    path=Path(root)/('disk.sqlite' if disk else 'memory.sqlite')
                    def snapshot(self):return dict(settings=cfg.model_dump(),status='running',positions=[])
                    def market_cycle(self,config,observations):outputs.append(observations)
                engine=Engine()
                if disk:engine.download_buffer=lambda:CandlePackets(Path(root)/'packets')
                stamp=int(time.time())//3600*3600
                rows=[dict(time=stamp-3600,open=100.,high=101.,low=99.,close=100.,volume=1.),dict(time=stamp,open=100.,high=101.,low=99.,close=100.,volume=1.)]
                def fetch(symbol,interval):
                    if symbol=='COIN5USDT':raise ValueError('fixture missing feed')
                    return rows
                runner=Runner(engine,fetch=fetch)
                runner.history=lambda symbol,interval,value:value
                runner.analysis=lambda symbol,config,value,now:([dict(time=stamp-3600,signal='Long',entry_sources=[])],100)
                runner.cycle(paced=False)
                self.assertEqual(runner.health['status'],'degraded')
                self.assertIn('COIN5USDT',runner.health['symbols'])
                self.assertFalse(list((Path(root)/'packets').iterdir()) if disk else [])
            self.assertEqual(outputs[0],outputs[1])
            self.assertEqual(list(outputs[0]),[s for s in cfg.symbols if s!='COIN5USDT'])
