"""Flat-only manual resets against the stateful exchange fixture; no real orders."""
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from tests import test_testnet as fixtures
from thoth.daily_allowance import preview, reset
from thoth.account_risk import sample


class DailyAllowanceTests(unittest.TestCase):
    setUp=fixtures.TestnetIntegration.setUp
    create=fixtures.TestnetIntegration.create
    tearDown=fixtures.TestnetIntegration.tearDown

    def ready(self):
        self.service.activate('ENABLE TESTNET ORDERS')
        self.service.pause()

    def test_reset_after_loss_is_persisted_without_orders_or_history_loss(self):
        self.ready()
        self.exchange.balance=92.
        state=self.service.state
        state['risk'].update(daily_stop=True,loss_used=8.,remaining=0.)
        state['status']='daily_stop'
        state['daily_resume_intent']=True
        state['equity_cashflows']={'transfer':{'time':123,'amount':5}}
        state['equity_cashflow_cursor_ms']=123
        state['risk']['seen_closures']=['old-trade']
        self.service.save()
        before=deepcopy(state)
        review=preview(self.service)
        self.exchange.calls.clear()
        reset(self.service,review['token'])
        current=self.service.load()
        self.assertEqual(current['risk']['baseline'],92)
        self.assertFalse(current['risk']['daily_stop'])
        self.assertEqual(current['risk']['loss_used'],0)
        self.assertFalse(current['entries'])
        self.assertFalse(current['daily_resume_intent'])
        self.assertEqual(current['equity_cashflows'],before['equity_cashflows'])
        self.assertEqual(current['equity_cashflow_cursor_ms'],123)
        self.assertEqual(current['risk']['seen_closures'],['old-trade'])
        self.assertEqual(len(current['daily_allowance_resets']),1)
        self.assertTrue(all(method=='GET' for method,path,params in self.exchange.calls))
        self.assertEqual(self.create().load()['daily_allowance_resets'],current['daily_allowance_resets'])
        with self.assertRaises(ValueError):reset(self.service,review['token'])

    def test_active_entries_and_external_positions_block_preview(self):
        self.service.activate('ENABLE TESTNET ORDERS')
        with self.assertRaisesRegex(ValueError,'Pause'):preview(self.service)
        self.service.pause()
        self.exchange.active['BTCUSDT']=dict(size='1',side='Buy',positionIdx=0,avgPrice='100')
        with self.assertRaisesRegex(ValueError,'Close all'):preview(self.service)

    def test_pending_orders_and_protection_locks_block(self):
        self.ready()
        self.exchange.orders['external']=dict(orderStatus='New')
        with self.assertRaisesRegex(ValueError,'outstanding'):preview(self.service)
        self.exchange.orders.clear()
        for change in ({'flatten_reason':'closing'}, {'status':'equity_trailing_stop'}, {'pending_signals':{'BTCUSDT':{}}}):
            with self.subTest(change=change):
                original=deepcopy(self.service.load())
                self.service.state.update(change);self.service.save()
                with self.assertRaises(ValueError):preview(self.service)
                self.service.state=original;self.service.save()

    def test_confirmation_expiry_equity_and_settings_changes_block_reset(self):
        self.ready()
        review=preview(self.service)
        self.now[0]+=31
        with self.assertRaisesRegex(ValueError,'expired'):reset(self.service,review['token'])
        review=preview(self.service)
        self.exchange.balance-=1
        with self.assertRaisesRegex(ValueError,'changed'):reset(self.service,review['token'])
        review=preview(self.service)
        self.service.state['config']['daily_loss_pct']+=1
        self.service.save()
        with self.assertRaisesRegex(ValueError,'changed'):reset(self.service,review['token'])
        self.assertFalse(self.service.load().get('daily_allowance_resets'))

    def test_wallet_failure_and_position_race_leave_budget_unchanged(self):
        self.ready()
        review=preview(self.service)
        before=deepcopy(self.service.load()['risk'])
        original=self.service.wallet
        def fail():raise RuntimeError('fixture wallet offline')
        self.service.wallet=fail
        with self.assertRaises(RuntimeError):reset(self.service,review['token'])
        self.assertEqual(self.service.load()['risk'],before)
        def race():
            equity=original()
            self.exchange.active['BTCUSDT']=dict(size='1',side='Buy',positionIdx=0,avgPrice='100')
            return equity
        self.service.wallet=race
        with self.assertRaisesRegex(ValueError,'remain closed'):reset(self.service,review['token'])
        self.assertEqual(self.service.load()['risk'],before)

    def test_reset_preserves_cooldown_and_next_midnight_rollover(self):
        self.ready()
        midnight=datetime(2026,12,20,tzinfo=timezone.utc).timestamp()
        self.now[0]=midnight-10
        self.service.state['status']='cooldown'
        self.service.state['risk']['pause_until']=midnight+600
        self.service.save()
        review=preview(self.service)
        reset(self.service,review['token'])
        state=self.service.load()
        self.assertEqual(state['status'],'cooldown')
        self.assertEqual(state['risk']['pause_until'],midnight+600)
        self.now[0]=midnight
        sample(state['risk'],95.,0,self.cfg,self.now[0])
        self.assertEqual(state['risk']['day'],'2026-12-20')
        self.assertEqual(state['risk']['baseline'],95.)
        self.assertFalse(state['entries'])
        self.assertEqual(state['risk']['pause_until'],midnight+600)

    def test_cross_midnight_confirmation_requires_new_preview(self):
        self.ready()
        midnight=datetime(2026,12,20,tzinfo=timezone.utc).timestamp()
        self.now[0]=midnight-1
        review=preview(self.service)
        self.now[0]=midnight+1
        with self.assertRaisesRegex(ValueError,'changed'):reset(self.service,review['token'])
