"""Display-only volatility/Fed regression coverage; no live credentials/orders."""
import _environment
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from thoth.app import app
from thoth.fed_calendar import FedCalendar, CALENDAR, meeting_dates, target_range
from thoth.volatility import measure, event_windows
from thoth.volatility_display import VolatilityDisplay

NOW = 300 * 6000000
CAL = '''<h4>2026 FOMC Meetings</h4><div class="fomc-meeting__month">December</div>
<div class="fomc-meeting__date">8-9*</div><h4>2027 FOMC Meetings</h4>
<div class="fomc-meeting__month">January</div><div class="fomc-meeting__date">26-27</div>
<div class="fomc-meeting__month">March</div><div class="fomc-meeting__date">16-17*</div>'''
STATEMENT = '<h1>Federal Reserve issues FOMC statement</h1><p>maintain the target range for the federal funds rate at 3-1/2 to 3-3/4 percent.</p>'


def candles(now=NOW):
    return [dict(time=now - (320-i)*300, open=100., high=101., low=99., close=100., volume=1.) for i in range(320)]


class VolatilityTests(unittest.TestCase):
    def test_completed_candles_and_forming_extreme_does_not_change_reading(self):
        rows = candles(); expected = measure(rows, NOW)
        self.assertEqual(expected['status'], 'normal'); self.assertEqual(expected['atr_pct'], 2.)
        self.assertEqual(measure(rows+[dict(time=NOW, open=100, high=9999, low=1, close=9000)], NOW), expected)

    def test_high_requires_two_distinct_completed_readings(self):
        rows = candles()
        for row in rows[-2:]:row.update(high=120., low=80.)
        reading = measure(rows, NOW)
        self.assertEqual((reading['status'],reading['previous_status']), ('high','high'))

    def test_low_and_stale_missing_invalid(self):
        rows = candles()
        for row in rows[-60:]:row.update(high=100.01, low=99.99)
        self.assertEqual(measure(rows,NOW)['status'],'low')
        self.assertEqual(measure(rows,NOW+600)['status'],'unavailable')
        self.assertEqual(measure(rows[:-150],NOW)['status'],'unavailable')
        self.assertEqual(measure(rows[:20]+rows[21:],NOW)['status'],'unavailable')
        rows[-1]['high']=float('nan')
        self.assertEqual(measure(rows,NOW)['status'],'unavailable')

    def test_event_windows_use_only_completed_data(self):
        release=NOW;rows=candles()+[dict(time=NOW+i*300,open=100,high=101,low=99,close=100,volume=1) for i in range(12)]
        before=event_windows(rows,release,NOW-300)
        self.assertEqual(before[0]['status'],'in_progress');self.assertEqual(before[1]['status'],'pending')
        after=event_windows(rows,release,NOW+900)
        self.assertEqual(after[1]['status'],'complete');self.assertEqual(after[2]['status'],'in_progress')
        self.assertEqual(after[1]['range_pct'],2.)
        missing=event_windows([r for r in rows if r['time']!=NOW+300],release,NOW+900)
        self.assertEqual(missing[1]['status'],'unavailable')

    def test_display_cache_rechecks_staleness_without_cached_status(self):
        now=[NOW];fetch=lambda s,i:candles()
        display=VolatilityDisplay(fetch=fetch,clock=lambda:now[0])
        self.assertEqual(display.read('ETHUSDT')['status'],'normal')
        now[0]+=600
        self.assertEqual(display.read('ETHUSDT')['status'],'unavailable')

    def test_fomc_dates_new_york_dst_and_statement_verification(self):
        dates=meeting_dates(CAL)
        self.assertEqual(dates[0].day,9);self.assertEqual(dates[0].hour,14)
        self.assertEqual(dates[1].astimezone(ZoneInfo('UTC')).hour,19)
        self.assertEqual(dates[2].astimezone(ZoneInfo('UTC')).hour,18)
        self.assertEqual(target_range(STATEMENT),'3-1/2 to 3-3/4%')
        self.assertIsNone(target_range(STATEMENT.replace('Federal Reserve issues FOMC statement','Unverified commentary')))

    def test_fed_cache_survives_restart_and_reports_stale(self):
        now=meeting_dates(CAL)[0].timestamp()+900
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'calendar.json'
            feed=FedCalendar(fetch_page=lambda url: CAL if url==CALENDAR else STATEMENT,clock=lambda:now,cache_path=path)
            feed.update();self.assertTrue(path.exists())
            snapshot=feed.snapshot();self.assertEqual(snapshot['status'],'current')
            self.assertEqual(snapshot['decision']['target_range'],'3-1/2 to 3-3/4%')
            restored=FedCalendar(fetch_page=lambda url: (_ for _ in ()).throw(OSError('offline')),clock=lambda:now+90001,cache_path=path)
            self.assertEqual(restored.snapshot()['status'],'stale')
            self.assertEqual(restored.snapshot()['decision'],snapshot['decision'])
            restored.update();self.assertEqual(restored.snapshot()['decision'],snapshot['decision'])

    def test_corrupt_fed_cache_does_not_prevent_app_start(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'calendar.json';path.write_text('{broken')
            feed=FedCalendar(clock=lambda:NOW,cache_path=path)
            self.assertEqual(feed.snapshot()['status'],'unavailable')

    def test_api_leaves_live_settings_positions_and_activation_untouched(self):
        from thoth.app import live
        with patch('thoth.app.volatility_display',VolatilityDisplay(fetch=lambda s,i:candles(),clock=lambda:NOW)):
            client=TestClient(app)
            before=live.snapshot()
            self.assertFalse(before['enabled_on_server']);self.assertFalse(before['entries'])
            response=client.get('/api/public/volatility/ETHUSDT')
            self.assertEqual(response.status_code,200);self.assertTrue(response.json()['display_only'])
            self.assertEqual(client.get('/api/public/volatility/ETHUSDT?release=1').status_code,422)
            self.assertEqual(client.get('/api/public/volatility/NOT_A_MARKET').status_code,422)
            self.assertTrue(client.get('/api/public/fed-calendar').json()['display_only'])
            after=live.snapshot()
            for key in ['config','positions','entries','management','closures']:self.assertEqual(before[key],after[key])
            self.assertFalse(after['enabled_on_server']);client.close()

    def test_api_outage_is_unavailable_without_synthetic_fallback(self):
        display=VolatilityDisplay(fetch=lambda s,i: (_ for _ in ()).throw(OSError('offline')))
        with patch('thoth.app.volatility_display',display):
            client=TestClient(app);response=client.get('/api/public/volatility/ETHUSDT');client.close()
        self.assertEqual(response.status_code,503);self.assertIn('no synthetic fallback',response.json()['detail'])
