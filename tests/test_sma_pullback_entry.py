"""Causal SMA pullback entries: later completed rejection, bounded expiry, proof checks."""
import unittest
from copy import deepcopy
from thoth.models import Settings
from thoth.entry_profiles import SMA30,sma_observation,validate,parameters
from test_entry_profiles import rows,NOW

class Pullback(unittest.TestCase):
    def config(self):return Settings(strategy=SMA30,symbols=['ETHUSDT'],entry_profile={'sma_entry_mode':'pullback','trend_filter_enabled':False})
    def source(self,side='Long',extra=0):
        values=[101.]*150+[99.]*50+[1000.]+[140.]*extra+[120.]
        if side=='Short':values=[1100.-v for v in values]
        source=rows('30',values,NOW)
        if side=='Long':source[-1].update(open=118.,low=110.,high=121.)
        else:source[-1].update(open=982.,low=979.,high=990.)
        return source
    def test_only_later_rejection_enters_both_directions(self):
        c=self.config()
        for side in ('Long','Short'):
            source=self.source(side);p=sma_observation(c,'ETHUSDT',source,[],NOW)
            self.assertEqual(p['entry_side'],side);self.assertIsNone(p['exit_side'])
            validate(c,'ETHUSDT',side,p['entry_context'],NOW)
            self.assertLess(p['entry_context']['entry_profile']['origin'],p['time'])
            bad=deepcopy(p['entry_context']);bad['entry_profile']['retest_rows'][-1]['low']=119.99 if side=='Long' else bad['entry_profile']['retest_rows'][-1]['low']
            if side=='Short':bad['entry_profile']['retest_rows'][-1]['high']=980.01
            with self.assertRaises(ValueError):validate(c,'ETHUSDT',side,bad,NOW)
    def test_cross_bar_does_not_enter_but_remains_exit(self):
        c=self.config();source=rows('30',[101.]*150+[99.]*50+[1000.],NOW)
        p=sma_observation(c,'ETHUSDT',source,[],NOW)
        self.assertIsNone(p['entry_side']);self.assertEqual(p['exit_side'],'Long')
        validate(c,'ETHUSDT','Long',p['entry_context'],NOW,exit=True)
    def test_missing_touch_expiry_and_no_replay(self):
        c=self.config();source=self.source();source[-1].update(open=119.95,low=119.9)
        self.assertIsNone(sma_observation(c,'ETHUSDT',source,[],NOW)['entry_side'])
        self.assertIsNone(sma_observation(c,'ETHUSDT',self.source(extra=8),[],NOW)['entry_side'])
        source=self.source();step=1800;later=deepcopy(source[-1]);later['time']+=step;source.append(later)
        self.assertIsNone(sma_observation(c,'ETHUSDT',source,[],NOW+step)['entry_side'])

class Execution(unittest.TestCase):
    def test_pullback_enters_once_and_stop_is_protected_on_fake_exchange(self):
        import tempfile
        from pathlib import Path
        from thoth.testnet import TestnetSupervisor
        from thoth.models import TestnetSettings
        from thoth.retained_management import signal_settings
        from test_testnet import Exchange
        with tempfile.TemporaryDirectory() as folder:
            clock=[NOW];exchange=Exchange(lambda:clock[0])
            service=TestnetSupervisor(Path(folder)/'account.sqlite',enabled=True,password_configured=True,client_factory=lambda *a,**k:exchange,credentials=lambda:('fixture','fixture'),clock=lambda:clock[0])
            service.configure(TestnetSettings(strategy=SMA30,timeframe='30',symbols=['ETHUSDT'],entry_profile_preset_applied=True,entry_profile={'sma_entry_mode':'pullback','trend_filter_enabled':False},dedicated_account=True,stop_dollars=.5))
            service.activate(service.confirmation);cfg=Settings(**signal_settings(service.state['config']))
            service.apply_signals(cfg.model_dump(),{'ETHUSDT':dict(time=int(NOW)//1800*1800-1800,mark=100,entry_side=None,exit_side=None)})
            source=Pullback().source();p=sma_observation(cfg,'ETHUSDT',source,[],NOW)
            service.apply_signals(cfg.model_dump(),{'ETHUSDT':p})
            self.assertEqual(len(exchange.orders),1,service.snapshot()['events'])
            link=next(iter(exchange.orders));exchange.fill(link);service.monitor()
            self.assertTrue(service.state['owned']['ETHUSDT']['protection_confirmed'])
            service.apply_signals(cfg.model_dump(),{'ETHUSDT':p})
            self.assertEqual(len(exchange.orders),1)

class CombinedTiming(unittest.TestCase):
    def test_sma_component_uses_independent_pullback_timing_and_raw_cross_exits(self):
        from thoth.combined_ob_sma import STRATEGY,observation,validate,select
        cfg=Settings(strategy=STRATEGY,symbols=['ETHUSDT'],combined_ob_entries_enabled=False,combined_sma_entries_enabled=True,combined_sma_entry_mode='pullback')
        source=Pullback().source()
        p=observation('ETHUSDT',None,source,NOW,cfg=cfg)
        context=p['combined_candidates']['SMA']['entry_context']
        validate('ETHUSDT','Long',context,NOW,strategy=STRATEGY,cfg=cfg)
        p['combined_block_entries']=False
        self.assertEqual(select('ETHUSDT',p,None,NOW,cfg)['signal'],'Long')
        # The cross bar itself arms a setup; existing opposite SMA positions still exit.
        cross_rows=rows('30',[101.]*150+[99.]*50+[1000.],NOW)
        p=observation('ETHUSDT',None,cross_rows,NOW,cfg=cfg);p['combined_block_entries']=False
        self.assertIsNone(select('ETHUSDT',p,None,NOW,cfg)['signal'])
        self.assertEqual(select('ETHUSDT',p,{'combined':{'component':'SMA'}},NOW,cfg)['signal'],'Long')
        direct=Settings(**{**cfg.model_dump(),'combined_sma_entry_mode':'cross'})
        with self.assertRaises(ValueError):validate('ETHUSDT','Long',context,NOW,strategy=STRATEGY,cfg=direct)
