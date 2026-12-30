from .rejection_profiles import STRATEGIES as REJECTION_STRATEGIES, OB_STRATEGIES, SMA_FIRST
import json
import asyncio
from contextlib import suppress
import os
from pathlib import Path

# This single-purpose server must create private state, journals and receipts.
os.umask(0o077)
from contextlib import asynccontextmanager

from .position_controls import PositionIdentity, PositionTrailingEdit
from .volatility_display import VolatilityDisplay
from .fed_calendar import FedCalendar
from .runner import Runner
from .auth import guard, PUBLIC_HOST, PASSWORD
from .connection import Connection
from .production import ProductionSupervisor,ProductionClient
from .testnet_feed import FeedAdapter
from .verification import reference_status
from .indicator import evaluate
from urllib.error import URLError

from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .market import candles, sma, quote, chart_history
from .models import Settings, TestnetSettings, TestnetActivation
from .timeframes import INTERVALS
from .trailing_observation import TrailingObservation,ObservationSettings
from .push_notifications import PushNotifications
from .late_hour_comparison import LateHourComparison,ComparisonSettings
from .volume_delta_comparison import VolumeDeltaComparison
from .crypto_ob_comparison import CryptoOBComparison
from .trend_pullback import TrendPullbackObservation,ResearchSettings

ROOT = Path(__file__).resolve().parent.parent
live_feed = None
retained_feed = None
live_connection = Connection(ProductionClient,environment='live')


async def sync_display_calendar():
    # Separate public data task; no trading state or exchange credentials.
    await asyncio.sleep(1)
    while True:
        await asyncio.to_thread(fed_calendar.update)
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(app):
    global live_feed,retained_feed
    phone_alerts.start()
    trailing_observation.start()
    late_hour_comparison.start()
    volume_delta_comparison.start()
    crypto_ob_comparison.start()
    trend_pullback.start()
    live.trailing_observer=trailing_observation
    live.start()
    adapter=FeedAdapter(live)
    adapter.volume_delta_comparison=volume_delta_comparison
    live_feed=Runner(adapter,fetch=adapter.fetch)
    live_feed.late_hour_observer=late_hour_comparison
    live_feed.volume_delta_comparison=volume_delta_comparison
    live_feed.crypto_ob_comparison=crypto_ob_comparison
    live_feed.trend_pullback_observer=trend_pullback
    live_feed.start()
    from .retained_management import RetainedManager
    retained_feed=RetainedManager(live);retained_feed.start()
    calendar_task = asyncio.create_task(sync_display_calendar())
    try:
        yield
    finally:
        calendar_task.cancel()
        with suppress(asyncio.CancelledError):
            await calendar_task
        retained_feed.stop()
        live_feed.stop()
        live.stop()
        trailing_observation.stop()
        late_hour_comparison.stop()
        volume_delta_comparison.stop()
        crypto_ob_comparison.stop()
        trend_pullback.stop()
        phone_alerts.stop()


app = FastAPI(title='THOTH live trading desk', version='0.4.0', lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', '[::1]', 'testserver'] + ([PUBLIC_HOST] if PUBLIC_HOST else []))
# Preserve the existing live.sqlite location and journals on upgrades.
# THOTH_DB remains a compatibility locator; no simulation database is opened.
DATA = Path(os.environ.get('THOTH_DB',str(ROOT/'data'/'live.sqlite'))).parent
volatility_display = VolatilityDisplay()
fed_calendar = FedCalendar(cache_path=DATA/'public-fed-calendar.json')
live = ProductionSupervisor(DATA/'live.sqlite',enabled=os.environ.get('THOTH_ENABLE_LIVE')=='1',password_configured=bool(PASSWORD),allow_unverified=os.environ.get('THOTH_ALLOW_UNVERIFIED_LIVE')=='1')
trailing_observation=TrailingObservation(DATA/'trailing-observation.sqlite',DATA/'live.sqlite')
late_hour_comparison=LateHourComparison(DATA/'late-hour-comparison.sqlite',DATA/'live.sqlite')
volume_delta_comparison=VolumeDeltaComparison(DATA/'volume-delta-comparison.sqlite')
crypto_ob_comparison=CryptoOBComparison(DATA/'crypto-ob-comparison.sqlite')
trend_pullback=TrendPullbackObservation(DATA/'trend-pullback-observation.sqlite')
phone_alerts=PushNotifications(DATA/'phone-alerts.sqlite',DATA/'live.sqlite',
    'https://'+PUBLIC_HOST if PUBLIC_HOST else 'mailto:operator@localhost')


@app.middleware('http')
async def same_origin(request: Request, call_next):
    allowed={'localhost','127.0.0.1','::1','testserver'}|({PUBLIC_HOST} if PUBLIC_HOST else set())
    if request.url.hostname not in allowed:
        from starlette.responses import JSONResponse
        return JSONResponse({'detail':'Invalid host'},status_code=400)
    # Reject browser cross-origin mutations; no CORS enabled.
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        if origin and origin != str(request.base_url).rstrip('/'):
            from starlette.responses import JSONResponse
            return JSONResponse({'detail': 'Cross-origin request rejected'}, status_code=403)
        if request.headers.get('sec-fetch-site') == 'cross-site':
            from starlette.responses import JSONResponse
            return JSONResponse({'detail': 'Cross-site request rejected'}, status_code=403)
    response = await guard(request)
    if response is None:
        response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    return response


@app.exception_handler(ValueError)
async def invalid(request, exc):
    from starlette.responses import JSONResponse
    return JSONResponse({'detail': str(exc)}, status_code=409)


@app.get('/healthz')
def health():
    return {'status':'ok','version':'0.4.0'}


@app.get('/api/live/fast-movers')
def fast_movers(limit: int=Query(50,ge=1,le=300)):
    from .entry_diagnostics import fast_movers as read_fast_movers
    return read_fast_movers(live.path,live.clock(),limit)


@app.get('/api/live/entry-diagnostics')
def entry_diagnostics(limit: int=Query(50,ge=1,le=100),offset: int=Query(0,ge=0),symbol: str | None=Query(None,pattern=r'^[A-Z0-9]{1,30}USDT$')):
    from .entry_diagnostics import read
    return read(live.path,limit,offset,symbol)


@app.get('/api/phone-alerts')
def phone_alert_status():
    return phone_alerts.status()


@app.post('/api/phone-alerts/enable')
def phone_alert_enable(value: dict):
    return {'id':phone_alerts.register(value)}


@app.post('/api/phone-alerts/disable')
def phone_alert_disable(value: dict):
    phone_alerts.remove(value)
    return {'disabled':True}


@app.post('/api/phone-alerts/test')
def phone_alert_test(value: dict):
    phone_alerts.test(value)
    return {'queued':True}


@app.get('/api/readiness')
def readiness():
    live_state=live.snapshot()
    reference=reference_status(live_state['config'],DATA/'validation')
    healthy=bool(live_state['last_monitor'] and __import__('time').time()-live_state['last_monitor']<15)
    return {'live_ready':bool(live_state['entries'] and live_state['status']=='running' and healthy and not live_state['entry_schedule']['blocked'] and (reference['verified'] or live.allow_unverified)),
        'live_entries_armed':bool(live_state['entries'] and live_state['status']=='running'),'entry_schedule':live_state['entry_schedule'],
        'unverified_live_allowed':live.allow_unverified,'live_reference':reference,
        'public_host_configured':bool(PUBLIC_HOST),'authentication_configured':bool(PASSWORD)}


@app.get('/api/live')
def exchange_status(request: Request):
    result=live.snapshot()
    result['feed_health']=live_feed.health if live_feed else None
    return result


@app.get('/api/live/trend-pullback/export')
def trend_pullback_export():
    return trend_pullback_report_data(-1,0)


@app.get('/api/live/trend-pullback')
def trend_pullback_report(limit: int=Query(50,ge=1,le=100),offset: int=Query(0,ge=0)):
    return trend_pullback_report_data(limit,offset)


def trend_pullback_report_data(limit,offset):
    from .trend_pullback import SUPPORTED
    report=trend_pullback.report(limit,offset)
    report.update(collection_supported=live.state['config']['strategy'] in SUPPORTED,
        market_connected=bool(live.client and live.state['management']),selected_strategy=live.state['config']['strategy'])
    return report


@app.put('/api/live/trend-pullback/settings')
def trend_pullback_settings(settings: ResearchSettings):
    return trend_pullback.configure(settings)


@app.get('/api/live/crypto-ob-comparison/export')
def crypto_ob_comparison_export():
    return crypto_ob_comparison.report(-1,0)


@app.get('/api/live/crypto-ob-comparison')
def crypto_ob_comparison_report(limit: int=Query(50,ge=1,le=100),offset: int=Query(0,ge=0)):
    report=crypto_ob_comparison.report(limit,offset)
    report.update(collection_supported=live.state['config']['strategy']=='crypto_ob_strength_1h_close',
        market_connected=bool(live.client and live.state['management']))
    return report


@app.put('/api/live/crypto-ob-comparison/settings')
def crypto_ob_comparison_settings(settings: ComparisonSettings):
    return crypto_ob_comparison.configure(settings)


@app.get('/api/live/volume-delta-comparison/export')
def volume_delta_report_export():
    return volume_delta_comparison.report(-1,0)


@app.get('/api/live/volume-delta-comparison')
def volume_delta_report(limit: int=Query(50,ge=1,le=100),offset: int=Query(0,ge=0)):
    report=volume_delta_comparison.report(limit,offset)
    report.update(collection_supported=live.state['config']['strategy'] in ('volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit'),market_connected=bool(live.client and live.state['management']),selected_strategy=live.state['config']['strategy'])
    return report


@app.put('/api/live/volume-delta-comparison/settings')
def volume_delta_comparison_settings(settings: ComparisonSettings):
    return volume_delta_comparison.configure(settings)


@app.get('/api/live/late-hour-comparison')
def late_hour_report(limit: int=Query(50,ge=1,le=100),offset: int=Query(0,ge=0)):
    from .late_hour_comparison import SUPPORTED_STRATEGIES
    report=late_hour_comparison.report(limit,offset)
    selected=live.state['config']['strategy']
    if selected in SUPPORTED_STRATEGIES:report['strategy']=selected
    if selected=='order_block_sr_1h_early':
        from .early_hour import rules
        report['rules']=rules(Settings(**{k:v for k,v in live.state['config'].items() if k in Settings.model_fields}))
    report.update(selected_strategy=selected,collection_supported=selected in SUPPORTED_STRATEGIES,
        market_connected=bool(live.client and live.state['management']),
        feed_status=live_feed.health.get('status') if live_feed else 'not_started')
    return report


@app.put('/api/live/late-hour-comparison/settings')
def late_hour_settings(settings: ComparisonSettings):
    return late_hour_comparison.configure(settings)


@app.get('/api/live/trailing-comparison')
def trailing_comparison(limit: int=Query(50,ge=1,le=100),offset: int=Query(0,ge=0)):
    return trailing_observation.report(limit,offset)


@app.put('/api/live/trailing-comparison/settings')
def trailing_comparison_settings(settings: ObservationSettings):
    return trailing_observation.configure(settings)


@app.get('/api/live/signal-decisions')
def signal_decisions(symbol: str | None = Query(None,pattern=r'^[A-Z0-9]{1,30}USDT$'),limit: int = Query(50,ge=1,le=200)):
    with live.db() as db:
        rows=db.execute('SELECT payload FROM signal_decisions'+(' WHERE symbol=?' if symbol else '')+' ORDER BY id DESC LIMIT ?',
            (symbol,limit) if symbol else (limit,)).fetchall()
    return {'items':[json.loads(row[0]) for row in rows]}


@app.get('/api/live/signal-alerts')
def signal_alerts(symbol: str | None = Query(None,pattern=r'^[A-Z0-9]{1,30}USDT$'),limit: int = Query(50,ge=1,le=100),offset: int = Query(0,ge=0),watch_ids: str | None = Query(None,pattern=r'^\d+(,\d+){0,199}$')):
    from .signal_alerts import read_alerts
    return read_alerts(live.path,symbol,limit,offset,{int(value) for value in watch_ids.split(',')} if watch_ids else set())


@app.get('/api/live/scan-checks/export')
def scan_checks_export():
    from .signal_alerts import read_scan_checks
    return read_scan_checks(live.path,limit=None)


@app.get('/api/live/scan-checks')
def scan_checks_report(limit: int=Query(50,ge=1,le=100),offset: int=Query(0,ge=0)):
    from .signal_alerts import read_scan_checks
    return read_scan_checks(live.path,limit,offset)


@app.get('/api/live/signal-alerts/export')
def export_signal_alerts():
    # One retained snapshot, independent of dashboard filter/page. No new orders.
    from .signal_alerts import read_alerts
    return read_alerts(live.path,limit=None)


@app.get('/api/live/market-leaders')
def market_leader_lists():
    from .market_leaders import report
    return report()


@app.get('/api/live/watchlist-review')
def watchlist_review(scope: str = Query('current',pattern=r'^(current|all)$')):
    from .watchlist_review import read
    return read(live.path,scope)


@app.get('/api/live/history/export')
def export_trade_history():
    # One query returns all retained trades, independent of UI filters/pagination.
    return live.history(limit=-1)


@app.get('/api/live/history')
def trade_history(symbol: str | None = Query(None,pattern=r'^[A-Z0-9]{1,30}USDT$'),limit: int = Query(50,ge=1,le=100),offset: int = Query(0,ge=0)):
    return live.history(symbol,limit,offset)


@app.get('/api/live/analysis')
def trade_analysis(symbol: str | None = Query(None,pattern=r'^[A-Z0-9]{1,30}USDT$'),strategy: str | None = Query(None,pattern='^(combined_sma_trend_30m|macd_daily_open_thursday|combined_sma_trend_15m|combined_sweep_choch_30m|combined_ob_sma_72h_cake_ena|ob_strength_72h_50|combined_ob1h_sma50200_30m|sr_breakout|sma_cross|sma_7_50|price_sma50_30m_close|crypto_ob_strength_1h_close|ob_strength_1h_standalone|crypto_ob_strength_1h_all50_closeonly|crypto_ob_strength_1h_volatility5m|crypto_ob_strength_sma200_closeonly|crypto_ob_strength_sma200_hours|ob_4h_second_rejection_close|ob_4h_second_rejection_trailing175|sma50_4h_first_rejection_close|crypto_ob_strength_daily_sma750_hours|trend_major_pullback_30m_close|trend_major_breakout_30m_close|major_pullback_30m_intrabar|sr_sma_7_50|sr_rsi_daily|sr_inverse_intrabar|volume_delta_intrabar|volume_delta_1h_midpoint|volume_delta_1h_midpoint_sma7_exit|volume_delta_1h_windows_sma7_14_exit|volume_delta_1h_windows_no_sma_exit|sr_rsi_volume_gate|sr_order_block_gate|sr_volume_intrabar|sr_4h_daily_unfiltered|sma_7_50_intrabar|order_block_intrabar|order_block_sr_intrabar|order_block_sr_1h|order_block_sr_1h_inverted_close|order_block_sr_1h_close|order_block_sr_1h_early|ob_sr_hour_gate|ob_sr_windows_two_direction|ob_sr_30m_close_two_direction|ob_sr_30m_delayed|sr_rsi_30m_delayed|ob_sr_minute_hourly|sr_hourly_intrabar|rsi_hourly_intrabar|unknown)$'),time_basis: str=Query('entry',pattern=r'^(entry|exit)$'),source: str | None=Query(None,max_length=512)):
    return live.analysis(symbol,strategy,time_basis,source)


@app.put('/api/live/settings')
def exchange_settings(request: Request,config: TestnetSettings):
    return live.configure(config)


@app.post('/api/live/activate')
def exchange_activate(request: Request,activation: TestnetActivation):
    try:return live.activate(activation.confirmation)
    except ValueError:raise
    except Exception:raise HTTPException(502,'Account preflight unavailable; inspect networking and credential configuration') from None


@app.post('/api/live/pause')
def exchange_pause(request: Request):
    return live.pause()


@app.post('/api/live/close-all')
def exchange_close_all(request: Request):
    try:return live.close_all()
    except ValueError:raise
    except Exception:raise HTTPException(502,'Close operation unavailable; check Bybit and reconcile positions') from None


@app.post('/api/live/positions/{symbol}/close')
def close_individual_position(symbol: str, action: PositionIdentity):
    import re
    if not re.fullmatch(r'[A-Z0-9]{1,30}USDT',symbol):raise HTTPException(422,'Unsupported symbol')
    try:return live.close_position(symbol,action.position_id)
    except ValueError:raise
    except Exception:raise HTTPException(502,'Position close not yet confirmed; management will reconcile any pending request') from None


@app.put('/api/live/positions/{symbol}/trailing')
def edit_individual_trailing(symbol: str, edit: PositionTrailingEdit):
    import re
    if not re.fullmatch(r'[A-Z0-9]{1,30}USDT',symbol):raise HTTPException(422,'Unsupported symbol')
    try:return live.edit_position_trailing(symbol,edit)
    except ValueError:raise
    except Exception:raise HTTPException(502,'Position read unavailable; refresh protection and review before retrying') from None


from .daily_allowance import DailyAllowanceReset


@app.post('/api/live/daily-allowance/preview')
def daily_allowance_preview():
    from .daily_allowance import preview
    try:return preview(live)
    except ValueError:raise
    except Exception:raise HTTPException(502,'Account read unavailable; daily allowance was not changed') from None


@app.post('/api/live/daily-allowance/reset')
def daily_allowance_reset(action:DailyAllowanceReset):
    from .daily_allowance import reset
    try:return reset(live,action.token)
    except ValueError:raise
    except Exception:raise HTTPException(502,'Reset outcome not confirmed; refresh account state before retrying') from None


@app.post('/api/live/baseline')
def exchange_baseline(request: Request):
    return live.establish_baseline()


@app.get('/api/connection')
def account_connection(environment: str='live'):
    if environment!='live':raise HTTPException(422,'Unsupported connection environment')
    return live_connection.status()


@app.post('/api/connection/verify')
def verify_connection(environment: str='live'):
    if environment!='live':raise HTTPException(422,'Unsupported connection environment')
    return live_connection.verify()


@app.get('/api/runner')
def runner_status():
    return live_feed.health if live_feed else {'status': 'not_started'}


@app.get('/api/watchlist')
def watchlist():
    return json.loads((ROOT / 'watchlist.json').read_text())


@app.get('/api/public/fed-calendar')
def public_fed_calendar():
    return dict(fed_calendar.snapshot(), display_only=True)


@app.get('/api/public/volatility/{symbol}')
def public_volatility(symbol: str, release: int | None = None):
    import re
    import time
    if not re.fullmatch(r'[A-Z0-9]{1,30}USDT', symbol):
        raise HTTPException(422, 'Unsupported market')
    if release is not None and (release % 300 or abs(release - time.time()) > 366 * 86400):
        raise HTTPException(422, 'Choose a five-minute release time within one year.')
    try:
        return volatility_display.read(symbol, release)
    except (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError):
        raise HTTPException(503, 'Public volatility data unavailable; no synthetic fallback.') from None


@app.get('/api/quote/{symbol}')
def current_quote(symbol: str, environment: str = 'live'):
    import re
    if not re.fullmatch(r'[A-Z0-9]{1,30}USDT',symbol) or environment!='live':
        raise HTTPException(422,'Unsupported symbol or environment')
    try:return quote(symbol,environment)
    except Exception:raise HTTPException(502,'Current Bybit price unavailable') from None


@app.get('/api/chart/{symbol}')
def chart(symbol: str, interval: str = '1', environment: str = 'live', lookback: int = Query(1000,ge=1000,le=5000), include_rsi: bool=False,include_volume_delta: bool=False,include_order_block: bool=False):
    import re
    if not re.fullmatch(r'[A-Z0-9]{1,30}USDT', symbol) or interval not in INTERVALS or environment!='live':
        raise HTTPException(422, 'Unsupported symbol or interval')
    try:
        rows = chart_history(symbol,interval,lookback,'live') if lookback>1000 else candles(symbol, interval)
    except (URLError, TimeoutError, ValueError, KeyError) as exc:
        raise HTTPException(502, 'Bybit market data unavailable; no synthetic fallback used') from exc
    cfg = live.snapshot()['config']
    history_runner = live_feed if lookback==1000 and cfg['strategy'] not in ('volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit') else None
    history_notice=''
    try:
        history = history_runner.history(symbol, interval, rows) if history_runner else rows
    except ValueError as exc:
        if str(exc) not in ('Market history gap exceeds API window; backfill required',
                            'Candle history contains a gap; no automatic entries'):
            raise
        # A chart is a display replay, not execution continuity. Keep trading
        # checkpoints intact; replay only the fresh, validated public window.
        from .indicator_stream import validate
        for row in rows:validate(row)
        if any(b['time']-a['time']!=INTERVALS[interval] for a,b in zip(rows,rows[1:])):
            raise HTTPException(502,'Bybit chart candles contain a gap; refresh to retry') from exc
        history_runner=None
        history=rows
        history_notice='Saved history gap: chart replay uses the latest available Bybit candles. Trading history recovery is separate.'
    # Display replay is independent of execution. Hourly intrabar entries cannot
    # be reconstructed from OHLC; show labelled S/R reference arrows instead.
    display_strategy='sma_7_50' if cfg['strategy']=='sma_7_50_intrabar' else 'sr_breakout' if cfg['strategy'] in ('sr_hourly_intrabar','rsi_hourly_intrabar','sr_rsi_daily','sr_inverse_intrabar','sr_rsi_volume_gate','sr_order_block_gate','ob_sr_hour_gate','ob_sr_minute_hourly','sr_rsi_30m_delayed','sr_volume_intrabar','sr_4h_daily_unfiltered','trend_major_pullback_30m_close','trend_major_breakout_30m_close','major_pullback_30m_intrabar','order_block_intrabar','order_block_sr_intrabar','order_block_sr_1h','order_block_sr_1h_inverted_close','order_block_sr_1h_close','order_block_sr_1h_early') else cfg['strategy']
    if cfg['strategy'] in ('combined_sma_trend_30m','macd_daily_open_thursday','combined_sma_trend_15m','combined_sweep_choch_30m'):display_strategy='sr_breakout'
    if cfg['strategy'] in ('combined_ob1h_sma50200_30m', 'ob_strength_1h_60h','combined_ob_sma_72h_cake_ena','ob_strength_72h_50'):display_strategy='sr_breakout'
    if cfg['strategy'] in REJECTION_STRATEGIES and interval!='240':display_strategy='sr_breakout'
    if cfg['strategy'] in ('crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone') and interval!='60':display_strategy='sr_breakout'
    display_overrides=dict(major=True,minor=False,sma_enabled=False,sma_7_50_filter_enabled=False) if display_strategy=='sr_breakout' else {}
    chart_cfg = Settings(**{**{k:v for k,v in cfg.items() if k in Settings.model_fields}, **display_overrides,'strategy':display_strategy,'timeframe': interval}).model_copy(update={'timeframe':interval})
    analysis = [b for b in (history_runner.analysis(symbol,chart_cfg,history,__import__('time').time())[0] if history_runner else evaluate(history,chart_cfg,symbol=symbol)) if b['time'] >= rows[0]['time']]
    if cfg['strategy'] in ('combined_sma_trend_30m','macd_daily_open_thursday','combined_sma_trend_15m','combined_sweep_choch_30m'):
        from .entry_profiles import reference
        analysis=reference(chart_cfg.model_copy(update={'strategy':cfg['strategy'],'entry_profile':TestnetSettings(**cfg).entry_profile,'timeframe':cfg['timeframe']}),history,interval,__import__('time').time())
    if cfg['strategy'] in ('combined_ob1h_sma50200_30m', 'ob_strength_1h_60h','combined_ob_sma_72h_cake_ena','ob_strength_72h_50'):
        from .combined_ob_sma import reference
        analysis=reference(history,symbol,interval,__import__('time').time())
    volume_delta_status='';volume_delta_analysis=[]
    if include_volume_delta or cfg['strategy'] in ('volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit'):
        from .volume_delta import signal,reference_history
        now=__import__('time').time();v=chart_cfg.volume_delta
        volume_delta_analysis=analysis if cfg['strategy'] in ('volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit') else evaluate(history,chart_cfg.model_copy(update={'strategy':'volume_delta_intrabar'}),now)
        try:
            lower=[] if interval=='1' else chart_history(symbol,'1',3000 if interval=='D' else 1000,'live')
            historical=reference_history(rows,lower,interval,now,sma_filter=v.sma_filter,bull_type=v.bull_type,bear_type=v.bear_type,bullish_enabled=v.bullish,bearish_enabled=v.bearish) if interval!='1' else []
            by_time={item['time']:item for item in volume_delta_analysis}
            by_time.update({item['time']:item for item in historical})
            volume_delta_analysis=[by_time[stamp] for stamp in sorted(by_time)]
            current=signal(rows,lower,interval,now,sma_filter=v.sma_filter,bull_type=v.bull_type,bear_type=v.bear_type,
                bullish_enabled=v.bullish,bearish_enabled=v.bearish)
            volume_delta_analysis.append(dict(time=rows[-1]['time'],levels={},sma=None,signal=current['signal'],conflict=False,entry_sources=current['entry_sources']))
            volume_delta_status='Volume Delta · '+current['status']+'; delta '+str(current['delta'])+'; '+(current['signal']+' condition' if current['signal'] else 'no qualifying bullish/bearish signal after selected filters')+('; '+str(len(historical))+' closed reference bars covered by real 1m data' if interval!='1' else '; historical 1m reference conditions available')
        except (ValueError,KeyError,URLError,TimeoutError):volume_delta_status='Current Volume Delta data unavailable; no signal fabricated'
    if cfg['strategy'] in ('volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit'):analysis=volume_delta_analysis
    sr_cfg=chart_cfg.model_copy(update={'strategy':'sr_breakout','major':True,'minor':False,'sma_enabled':False,'sma_7_50_filter_enabled':False})
    sr_analysis=list(analysis) if sr_cfg==chart_cfg else [bar for bar in (history_runner.analysis(symbol,sr_cfg,history,__import__('time').time())[0] if history_runner else evaluate(history,sr_cfg)) if bar['time']>=rows[0]['time']]
    # Provisional display only: compare forming close to the last closed close
    # against confirmed levels. Do not confirm pivots using an unfinished candle.
    now=__import__('time').time();duration=INTERVALS[interval];start=int(now)//duration*duration
    if history and sr_analysis and history[-1]['time']==start and sr_analysis[-1]['time']==start-duration:
        previous=next((row for row in reversed(history) if row['time']==start-duration),None)
        if previous:
            latest=history[-1];levels=sr_analysis[-1]['levels'];crossed=[]
            for key,level in levels.items():
                if key.endswith('_minor'):continue
                value=level['value']
                if 'resistance' in key and previous['close']<=value<latest['close']:crossed.append((key,'Long'))
                if 'support' in key and previous['close']>=value>latest['close']:crossed.append((key,'Short'))
            sides={side for _,side in crossed};signal=next(iter(sides)) if len(sides)==1 else None
            sr_analysis.append(dict(time=start,close=latest['close'],levels=levels,sma=sr_analysis[-1].get('sma'),signal=signal,
                conflict=len(sides)>1,provisional=True,entry_sources=['sr:'+key for key,side in crossed if side==signal]))
    sr_reference_status='S/R chart arrows: Major families only; minor signals excluded, without trading entry filters; closed arrows confirmed, forming preview can change. Chart references do not prove a live order.'
    if cfg['strategy']=='ob_sr_hour_gate' and interval=='1':
        from .sr_bounce import evaluate as bounce_rejection
        by_time={row['time']:row for row in history}
        sr_analysis=[{**bar,**bounce_rejection(by_time[bar['time']],by_time.get(bar['time']-60,{}).get('close'),bar.get('levels',{}),chart_cfg)}
            for bar in sr_analysis if bar['time'] in by_time]
        analysis=sr_analysis
        sr_reference_status='1-minute S/R Bounce/Rejection ONLY: exact uploaded Pine touch/close/previous-close rules. Closed references are confirmed; forming entry preview may change. Hourly S/R remains breakout. Arrows do not prove a live order.'

    if (cfg['strategy']=='ob_sr_windows_two_direction' and interval in ('1','60')) or (cfg['strategy'] in ('ob_sr_30m_close_two_direction','ob_sr_30m_delayed','sr_rsi_30m_delayed') and interval in ('1','30')) or (cfg['strategy']=='sr_4h_daily_unfiltered' and interval in ('240','D')):
        from .sr_bounce import evaluate as bounce_rejection
        by_time={row['time']:row for row in history};combined=[]
        for bar in sr_analysis:
            if bar['time'] not in by_time:continue
            native=bounce_rejection(by_time[bar['time']],by_time.get(bar['time']-duration,{}).get('close'),bar.get('levels',{}),chart_cfg)
            sides={v['signal'] for v in (bar,native) if v.get('signal')}
            signal=next(iter(sides)) if len(sides)==1 and not native['conflict'] and not bar.get('conflict') else None
            sources=sorted({source for v in (bar,native) if signal and v.get('signal')==signal for source in v.get('entry_sources',[])})
            combined.append({**bar,'signal':signal,'entry_sources':sources,'conflict':len(sides)>1 or native['conflict']})
        sr_analysis=combined;analysis=sr_analysis
        sr_reference_status='S/R Major breakout AND Bounce/Rejection on '+('30m delayed source; no 1m trading stage' if cfg['strategy'] in ('ob_sr_30m_delayed','sr_rsi_30m_delayed') else '30m and 1m; trading uses CLOSED candles only' if cfg['strategy']=='ob_sr_30m_close_two_direction' else '1h and 1m')+'. Forming previews may change; historical arrows do not replay the two-direction permission sequence.'

    if cfg['strategy']=='trend_major_breakout_30m_close' and interval=='30':
        from .trend_breakout_live import evaluate_breakout
        by_time={r['time']:r for r in history};prior={b['time']:b for b in sr_analysis};references=[]
        for bar in sr_analysis:
            previous=by_time.get(bar['time']-duration,{})
            levels=prior.get(bar['time']-duration,{}).get('levels',{})
            raw=evaluate_breakout(by_time[bar['time']],previous.get('close'),levels)
            references.append({**bar,**raw})
        sr_analysis=references;analysis=references
        sr_reference_status='Closed 30m Major breakout references only. LIVE entries additionally require CLOSED 1h SMA200 direction and a timely 0.25 ATR distance check. Reference arrows are not proof of orders.'
    if cfg['strategy'] in ('trend_major_pullback_30m_close','major_pullback_30m_intrabar') and interval=='30':
        from .sr_bounce import evaluate as native_pullback
        by_time={r['time']:r for r in history};prior={b['time']:b for b in sr_analysis};references=[]
        for bar in sr_analysis:
            previous=by_time.get(bar['time']-duration,{})
            levels=prior.get(bar['time']-duration,{}).get('levels',{})
            raw=native_pullback(by_time[bar['time']],previous.get('close'),levels,chart_cfg)
            references.append({**bar,**raw})
        sr_analysis=references;analysis=references
        sr_reference_status='Closed 30m Major bounce/rejection references only. LIVE entries additionally require CLOSED 1h SMA200 direction and a timely 0.25 ATR distance check. Reference arrows are not proof of orders.'
    if cfg['strategy']=='major_pullback_30m_intrabar':
        sr_reference_status='30m Major bounce/rejection setup references; LIVE needs CLOSED 15m bounce/rejection at the SAME level, plus 0.25 ATR distance. NO SMA or fixed entry windows. Reference arrows are not proof of orders.'
        if interval=='15':
            from .major_pullback_intrabar import chart_references
            try:
                source_rows=chart_history(symbol,'30',min(5000,max(1000,(lookback+1)//2+500)),'live') if lookback>1000 else candles(symbol,'30')
                source_cfg=chart_cfg.model_copy(update=dict(strategy='sr_breakout',timeframe='30',major=True,minor=False,sma_enabled=False,sma_7_50_filter_enabled=False))
                if history_runner:
                    source_rows=history_runner.history(symbol,'30',source_rows)
                    source_states=history_runner.analysis(symbol,source_cfg,source_rows,__import__('time').time())[0]
                else:source_states=evaluate(source_rows,source_cfg)
                sr_analysis=chart_references(history,source_states,source_cfg,__import__('time').time());analysis=sr_analysis
                sr_reference_status='15m bounce/rejection references against the SAME 30m Major levels used for LIVE confirmation. LIVE also requires a matching 30m setup and 0.25 ATR distance. Forming previews can change; confirmation waits for 15m close. NO SMA or fixed entry windows.'
            except (ValueError,KeyError,URLError,TimeoutError) as exc:
                sr_analysis=[];analysis=[]
                sr_reference_status='30m Major levels unavailable for 15m confirmation references: '+str(exc)[:160]
    if cfg['strategy']=='sr_4h_daily_unfiltered':sr_reference_status='4h/Daily Major S/R breakout AND bounce/rejection. Live decisions are intrabar; historical arrows show sampled candle references and cannot replay all intrabar events.'
    if cfg['strategy']=='price_sma50_30m_close':sr_reference_status='S/R overlays are display only; they do not trigger the Price × SMA50 strategy.'

    rsi_analysis=[]
    if include_rsi:
        rsi_cfg=Settings(**{k:v for k,v in cfg.items() if k in Settings.model_fields}).model_copy(update={'strategy':'rsi_hourly_intrabar','timeframe':interval})
        now=__import__('time').time()
        if history_runner:
            rsi_analysis=history_runner.analysis(symbol,rsi_cfg,history,now)[0]
            try:rsi_analysis=rsi_analysis+[history_runner.rsi_preview(symbol,rsi_cfg,history,now)]
            except ValueError:pass
        else:
            from .rsi import RSIState
            rsi_state=RSIState(rsi_cfg.rsi)
            for row in history:
                if row['time']<=now:rsi_analysis.append(rsi_state.step(row,INTERVALS[interval]))
        rsi_analysis=[bar for bar in rsi_analysis if bar['time']>=rows[0]['time']]
    order_block_analysis=[];order_block_status=''
    if include_order_block:
        from .order_block import reference
        from .models import OrderBlockSettings
        try:
            standalone=cfg['strategy'] in ('ob_sr_hour_gate','ob_sr_windows_two_direction','ob_sr_30m_close_two_direction','ob_sr_30m_delayed','ob_sr_minute_hourly') or cfg['strategy'] in ('order_block_intrabar','order_block_sr_intrabar','order_block_sr_1h','order_block_sr_1h_inverted_close','order_block_sr_1h_close','order_block_sr_1h_early')
            unfiltered=standalone or cfg['strategy']=='sma_7_50_intrabar'
            settings=OrderBlockSettings(filter_breaks=False) if standalone else OrderBlockSettings(bullish_formed=True,bearish_formed=True,supply_breakout=False,demand_breakdown=False,filter_breaks=False) if unfiltered else OrderBlockSettings(**cfg.get('order_block',{}))
            if cfg['strategy'] in OB_STRATEGIES:
                from .rejection_profiles import reference as retest_reference
                order_block_analysis=retest_reference(history,symbol,__import__('time').time(),cfg['strategy']) if interval=='240' else []
                if order_block_analysis and history[-1]['time']>order_block_analysis[-1]['time']:
                    order_block_analysis.append({**order_block_analysis[-1],'time':history[-1]['time'],'signal':None,'events':[],'entry_sources':[],'display_carry':True})
            elif cfg['strategy'] in ('crypto_ob_strength_1h_close', 'crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'crypto_ob_strength_sma200_closeonly', 'crypto_ob_strength_sma200_hours', 'crypto_ob_strength_daily_sma750_hours', 'ob_strength_1h_standalone'):
                from .crypto_ob_strength import THRESHOLDS
                if cfg['strategy'] in ('crypto_ob_strength_sma200_hours', 'crypto_ob_strength_daily_sma750_hours', 'crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone'):
                    from .crypto_ob_hours import THRESHOLDS
                if cfg['strategy'] in ('crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone'):
                    from .crypto_ob_all50 import THRESHOLDS
                minimum=THRESHOLDS.get(symbol)
                now=__import__('time').time()
                settings=OrderBlockSettings(bullish_formed=True,bearish_formed=True,supply_breakout=False,demand_breakdown=False,filter_breaks=False)
                closed=[r for r in history if r['time']+3600<=now]
                order_block_analysis=reference(closed,settings,now,interval='60',formation_filter=False,minimum_strength=minimum) if interval=='60' and minimum is not None else []
                # Earlier admitted zones may later be narrowed by overlap. Do not display a subthreshold box.
                for item in order_block_analysis:
                    item['zones']={kind:[z for z in zones if abs(z['high']-z['low'])>=minimum] for kind,zones in item['zones'].items()}
                    if not item['ready']:item.update(signal=None,entry_sources=[],events=[])
                if order_block_analysis and history[-1]['time']>order_block_analysis[-1]['time']:
                    # Carry confirmed boxes to the current chart bar without computing a provisional signal.
                    order_block_analysis.append({**order_block_analysis[-1],'time':history[-1]['time'],'signal':None,'events':[],'entry_sources':[],'display_carry':True})
            else:
                order_block_analysis=reference(history,settings,__import__('time').time(),interval=interval,formation_filter=not unfiltered)
            label={'1':'1m','5':'5m','15':'15m','30':'30m','60':'1h','240':'4h','D':'Daily'}[interval]
            order_block_status=('Unfiltered Order Block '+label+' chart boxes; all four events, NO FILTERS. Live trading uses fixed '+('1h' if cfg['strategy']=='order_block_sr_1h' else '4h')+' intrabar signals with mandatory Volume > MA 20; these raw chart boxes do not establish volume qualification; chart timeframe is view only' if standalone else 'Unfiltered Order Block '+label+' chart boxes; no SMA/volume/other filters. When enabled, opposite FORMATION only exits the SMA strategy on 4h; block breaks do not exit. Chart timeframe is display only' if unfiltered else 'Order Block '+label+' chart references; SMA 200 uses the displayed timeframe; trading confirmation remains 5m for the S/R → Order Block strategy. History starts at loaded window, not proof of live orders')
            if cfg['strategy'] in OB_STRATEGIES:order_block_status='Frozen original CLOSED4h OB zones; newest23 per side displayed, all unbroken zones tracked for second separate rejection entries. Second-visit reference arrows require a CLOSED4h rejection; formation candles never enter. No SMA/strength/volume filters. Chart history depends on loaded warm-up; E/X marks actual fills.' if interval=='240' else 'Select4h to see this strategy’s frozen OB zones and second-rejection references. Other chart timeframes are display only.'
            if cfg['strategy']=='ob_sr_minute_hourly':order_block_status='Unfiltered Order Block chart references. Intrabar 1m OB/SR entries once per coin per UTC hour, total capped by Maximum Positions, during configured 5/10/15 minute window; opposite 1m closes only. NO entry filters. Chart timeframe is view only.'
            if cfg['strategy']=='trend_major_breakout_30m_close':order_block_status='Order Block overlays are display only; LIVE Trend + Major Breakout entries use closed 30m Major breakouts and closed 1h SMA200 direction.'
            if cfg['strategy']=='major_pullback_30m_intrabar':order_block_status='Order Block overlays are display only. LIVE uses 30m Major bounce/rejection plus CLOSED 15m confirmation, with no SMA filter.'
            if cfg['strategy']=='trend_major_pullback_30m_close':order_block_status='Order Block overlays are display only; LIVE Trend + Major Pullback entries use closed 30m Major bounce/rejection and closed 1h SMA200 direction.'
            if cfg['strategy'] in ('crypto_ob_strength_1h_close', 'crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'crypto_ob_strength_sma200_closeonly', 'crypto_ob_strength_sma200_hours', 'crypto_ob_strength_daily_sma750_hours', 'ob_strength_1h_standalone'):order_block_status=('CLOSED 1h Order Blocks meeting '+symbol+' raw minimum '+str(minimum)+' only. Subthreshold boxes and break arrows hidden. Formation references are not proof of fills; E/X marks actual trades.' if interval=='60' and minimum is not None else 'Select a candidate coin on the 1h chart to see strength-qualified Order Blocks.')
            if cfg['strategy']==SMA_FIRST:order_block_status='Order Block overlays are display only; SMA50 first rejection entries are P1 references on the CLOSED4h chart.'
            if cfg['strategy']=='price_sma50_30m_close':order_block_status='Order Block overlays are display only; they do not trigger Price × SMA50 entries.'
            if cfg['strategy']=='sr_rsi_30m_delayed':order_block_status='Order Block is display only; this strategy trades Major S/R OR six RSI signals, with no Order Block entries.'
            if cfg['strategy']=='ob_sr_30m_delayed':order_block_status='Unfiltered 30m Order Block chart references. Actual entries use the CLOSED 30m signal after a 7-minute delay at :07/:37; no 1m signal entry or exit.'
            if cfg['strategy']=='ob_sr_30m_close_two_direction':order_block_status='Unfiltered 30m and 1m Order Block references; live permission and all minute sequence actions require CLOSED candles. No hourly entry windows.'
            if cfg['strategy']=='ob_sr_windows_two_direction':order_block_status='Unfiltered 1h and 1m Order Block references; all four types. Live hourly window permission starts a two-direction minute sequence. Chart references are not actual orders.'
            if cfg['strategy']=='ob_sr_hour_gate':order_block_status='Unfiltered chart references. Single-use CLOSED 1h OB/SR selects coins; fresh intrabar 1m OB/SR enters either direction; opposite CLOSED 1m signals close only. NO entry filters. Chart timeframe is view only.'
            if cfg['strategy']=='order_block_sr_1h_early':order_block_status='Forming 1h references; qualified entries only :55–:00. Chart arrows do not show qualification or actual fills.'
            if cfg['strategy']=='order_block_sr_1h_close':order_block_status='Unfiltered Order Block chart references. Trading uses CLOSED 1h source signals, NORMAL position direction, NO entry filters. Chart timeframe is view only.'
            if cfg['strategy']=='order_block_sr_1h_inverted_close':order_block_status='Unfiltered Order Block chart references. Trading uses CLOSED 1h source signals, inverted position direction, NO entry filters. Chart timeframe is view only.'
        except ValueError as exc:order_block_status='Order Block references unavailable: '+str(exc)
    averages = [b for b in sma(history, 50 if cfg['strategy']=='price_sma50_30m_close' else 200 if cfg['strategy']=='sma_cross' else cfg['sma_length']) if b['time'] >= rows[0]['time']]
    return {'source': 'Bybit LIVE market data', 'candles': rows, 'sma': averages,
            'analysis': analysis,'sr_reference_status':sr_reference_status,'order_block_analysis':order_block_analysis,'order_block_status':order_block_status,'volume_delta_analysis':volume_delta_analysis,'volume_delta_status':volume_delta_status,'sr_analysis':sr_analysis,'chart_signal_strategy':display_strategy,'rsi_analysis':rsi_analysis,'rsi_status':('Fixed RSI Long/Short thresholds; levels do not adapt. Eight reference crossing types; no ML history window required. Arrows are not proof of an order.' if cfg.get('rsi',{}).get('calculation_mode')=='fixed' else 'Uploaded Pine array behavior: ML thresholds unavailable in the uploaded source; static RSI crossings are available. Chart arrows can include unfiltered crossings; trading uses the saved entry rules and filters.' if cfg.get('rsi',{}).get('calculation_mode')=='uploaded_pine' else 'Corrected ML RSI; eight reference crossing types. Arrows can include filtered-out crossings, not live trade evidence. '+('ML window ready' if rsi_analysis and rsi_analysis[-1]['ml_ready'] else 'Partial ML window / warming up')),
            'indicator_status': 'Experimental combined profile: saved setup and confirmation clocks; chart arrows are source references, not confirmed account entries' if cfg['strategy'] in ('combined_sma_trend_30m','macd_daily_open_thursday','combined_sma_trend_15m','combined_sweep_choch_30m') else ('Combined Strategies: OB Strength 1h; strict 72 New York entry hours/week; default cap 50; no all-week exceptions; source-reference chart arrows' if cfg['strategy']=='ob_strength_72h_50' else 'Combined Strategies: OB Strength 1h entries only; 72 New York entry hours/week plus selected all-week exceptions; shared position cap; chart arrows are source references, not combined fills') if cfg['strategy'] in ('combined_ob_sma_72h_cake_ena','ob_strength_72h_50') else 'Combined Strategies: OB Strength 1h entries only; 60 New York entry hours/week; shared position cap; chart arrows are source references, not combined fills' if cfg['strategy']=='combined_ob1h_sma50200_30m' else 'CLOSED1h OB / closed5m Normal-High volatility permission; enabled 60-hour New York entry schedule; opposite32/33 close-only exits' if cfg['strategy']=='crypto_ob_strength_1h_volatility5m' else 'CLOSED1h formed OB Strength · All50 · no SMA200/Daily/SMA7-50 or entry-hour block · entry minima and32/33 opposite close-only exits · editable sizing/protections' if cfg['strategy'] in ('crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone') else 'CLOSED4h first price rejection of SMA50 (50 completed closes, including deciding bar). Prior closing side must match; a wholly clear candle precedes the first return. Closing-side change/equality resets visits. Protection-only exits; no SMA7/50 or SMA200 filter.' if cfg['strategy']==SMA_FIRST else 'CLOSED4h OB second separate revisit; candle must close beyond zone edge. One clear4h candle between visits. Original zones frozen, far-edge wick invalidates. NO SMA7/50, SMA200, strength or volume filters. Protection-only exits; opposite entry signals ignored.' if cfg['strategy']=='ob_4h_second_rejection_close' else 'CLOSED 1h OB / completed Daily SMA7/50 confirmation (7 above 50 Long; below Short; equal/missing blocks entries). No hourly SMA200. Six New York entry-hour blocks; opposite CLOSED 1h OB at 32/33 strength exits independently of Daily confirmation. Chart boxes are entry-strength references; E/X marks fills.' if cfg['strategy']=='crypto_ob_strength_daily_sma750_hours' else 'CLOSED 1h OB / SMA200 / six blocked entry hours. New entries blocked 05–06, 08–09, 10–11, 12–13, 21–22, 23–00 New York. Exits remain active; opposite CLOSED 1h OB at 32/33 strength closes only. Chart boxes use entry thresholds; E/X show fills.' if cfg['strategy']=='crypto_ob_strength_sma200_hours' else 'CLOSED 1h OB; entry needs price above SMA200 for Long or below for Short; equality/missing data blocks entry. Opposite OB exit uses 32/33 of entry strength (3.03% lower), close only. Chart boxes use ENTRY thresholds; actual E/X marks show trades. Stops/trailing remain active.' if cfg['strategy'] in ('crypto_ob_strength_sma200_closeonly','crypto_ob_strength_sma200_hours','crypto_ob_strength_daily_sma750_hours') else 'CLOSED 1h formed Order Blocks only; fixed per-coin raw-width thresholds; no breaks, S/R, RSI or volume filter. $0.50 hard stop, opposite qualified formation reverses. Chart timeframe is display only; account risk limits remain active.' if cfg['strategy']=='crypto_ob_strength_1h_close' else '30m Major pullback + CLOSED 15m bounce/rejection at the same Major level; NO SMA, NO 1h confirmation, NO fixed entry windows. Saved sizing/exits; 0.25 ATR distance. Chart reference previews do not prove an order.' if cfg['strategy']=='major_pullback_30m_intrabar' else 'Trend + Major Breakout: CLOSED 1h SMA200 direction + CLOSED 30m Major breakout; entry within 0.25 ATR with a 2 bps buffer. Saved account sizing and exits. Chart averages use the displayed timeframe; the mandatory trend always uses completed 1h candles.' if cfg['strategy']=='trend_major_breakout_30m_close' else 'Trend + Major Pullback: CLOSED 1h SMA200 direction + CLOSED 30m Major bounce/rejection; entry within 0.25 ATR with a 2 bps buffer. Saved account sizing and exits. Chart averages use the displayed timeframe; the mandatory trend always uses completed 1h candles.' if cfg['strategy']=='trend_major_pullback_30m_close' else 'INTRABAR 4h OR Daily Major S/R: breakout + bounce/rejection; no indicator entry filters. Selected opposite action and protections remain active.' if cfg['strategy']=='sr_4h_daily_unfiltered' else 'CLOSED 30m price versus SMA50, not SMA7/50. First cross above Long; first cross below Short. Same-side bars and equality touches do not refire. No :07/:37 delay. No 1m signal stage. Chart references use the displayed timeframe; trading stays on closed 30m candles. Selected opposite action and protections remain active.' if cfg['strategy']=='price_sma50_30m_close' else 'CLOSED 30m Major S/R OR six fixed RSI signals; direct entry :07/:37. No Order Block or 1m signal stage. Opposing sources skip. Stops/trailing/breakeven remain active.' if cfg['strategy']=='sr_rsi_30m_delayed' else 'CLOSED 30m Order Block / Major S/R signal saved, then direct entry :07 or :37 (7 minutes after close). No 1m signal entry or exit. Breakout + bounce/rejection; no minors. Stops/trailing and selected opposite action remain active.' if cfg['strategy']=='ob_sr_30m_delayed' else 'CLOSED 30m permission → CLOSED 1m entry, reverse, exit only. Both long-term and short-term Major S/R; NO minor signals; breakout + bounce/rejection. No hourly entry windows. Chart previews are references, not trades.' if cfg['strategy']=='ob_sr_30m_close_two_direction' else 'Forming 1h window permission; fresh 1m first entry, one reversal, then close only. Major S/R breakout AND bounce/rejection on both timeframes. Historical chart arrows do not replay sequence state. E/X marks actual trades.' if cfg['strategy']=='ob_sr_windows_two_direction' else 'Volume Delta :30 entries use the forming 1h candle. EXIT ONLY on completed 1m price versus SMA7: below closes Long, above closes Short; equality holds. Chart timeframe is display only; recorded trade markers show executions.' if cfg['strategy']=='volume_delta_1h_midpoint_sma7_exit' else 'Volume Delta 1h :30 decision: displayed closed-candle arrows are references, not historical :30 decisions; actual entries use recorded E/X markers. Opposing wick is measurement only.' if cfg['strategy'] in ('volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit') else 'Intrabar 1m Order Block OR Major S/R; first fresh signal opens either direction; once per coin per UTC hour; total entries capped by Maximum Positions; configurable first 5/10/15 minute entry window; opposite 1m signal closes only. NO filters. Chart timeframe is view only.' if cfg['strategy']=='ob_sr_minute_hourly' else 'Single-use CLOSED 1h OB/SR breakout permission selects coin; minute S/R is native Bounce/Rejection ONLY; Order Block unchanged; NEW intrabar 1m OB/SR chooses either direction; opposite CLOSED 1m signal closes only. A later CLOSED 1h signal is required after each entry. NO filters. Chart timeframe is view only.' if cfg['strategy']=='ob_sr_hour_gate' else '1h forming Order Block OR Major S/R; qualified early entries :55–:00; selected opposite action remains active.' if cfg['strategy']=='order_block_sr_1h_early' else '1h CLOSED Order Block OR Major S/R; NORMAL entries after bar close; NO entry filters. Bullish opens Long; bearish opens Short. Chart timeframe is view only.' if cfg['strategy']=='order_block_sr_1h_close' else '1h CLOSED Order Block OR Major S/R; INVERTED entries after bar close; NO volume filter. Raw chart arrows/boxes show source direction; actual positions use the opposite side. Chart timeframe is view only.' if cfg['strategy']=='order_block_sr_1h_inverted_close' else ('1h' if cfg['strategy']=='order_block_sr_1h' else '4h')+' Order Block OR Major S/R entries, independently. Both require Volume > MA 20 and use the forming candle. Historical references are not proof of qualified orders.' if cfg['strategy'] in ('order_block_sr_intrabar','order_block_sr_1h','order_block_sr_1h_inverted_close','order_block_sr_1h_close','order_block_sr_1h_early') else '4h Order Block intrabar: Bullish formation / Supply breakout opens Long; Bearish formation / Demand breakdown opens Short. Volume > MA 20 is mandatory for every entry, with no candle-close wait. All other entry filters remain off. Historical raw chart boxes are references, not proof of qualified orders.' if cfg['strategy']=='order_block_intrabar' else '4h SMA 7/50 intrabar Reversal strategy. Historical SMA arrows are candle-close references and cannot reconstruct every sampled live crossover. Optional opposite 4h Order Block formation exit without filters; breaks ignored. SMA Reversal, stops, trailing and account risk remain.' if cfg['strategy']=='sma_7_50_intrabar' else 'S/R-only 4h/D permission, then 5m Order Block confirmation in either direction; SMA 200: formation inverted; supply break above / demand break below. Historical references are not proof of orders.' if cfg['strategy']=='sr_order_block_gate' else 'Two-stage strategy: 4h/Daily permission, then 1m Volume Delta entry in either direction. Historical chart arrows do not reconstruct gate state. E/X marks recorded trades.' if cfg['strategy']=='sr_rsi_volume_gate' else ('Volume Delta 1-minute candle-volume proxy; no VWAP divergence entries; no SMA exit. Historical delta references require complete actual 1-minute data. '+volume_delta_status) if cfg['strategy'] in ('volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit') else 'Inverse strategy: underlying S/R arrows show the original direction; actual entries take the opposite side. Minute exits are inverted too: actual Short exits below, actual Long exits above (SMA 7/50).' if cfg['strategy']=='sr_inverse_intrabar' else 'S/R reference arrows: confirmed candle-close breakouts on the displayed timeframe; not historical live intrabar triggers. E/X marks recorded trades' if cfg['strategy'] in ('sr_hourly_intrabar','rsi_hourly_intrabar','sr_rsi_daily','sr_inverse_intrabar','sr_rsi_volume_gate','sr_order_block_gate','ob_sr_hour_gate','ob_sr_minute_hourly','sr_volume_intrabar') else 'Confirmed SMA 7/50 crossover; independent comparison pending' if cfg['strategy']=='sma_7_50' else 'Independent S/R or SMA 7/50 entries; conflicting signals skipped' if cfg['strategy']=='sr_sma_7_50' else 'Confirmed SMA 7/200 crossover; independent comparison pending' if cfg['strategy']=='sma_cross' else 'Experimental S/R port; TradingView parity verification pending',
            'history_notice':history_notice,'last_candle_closed': False,'requested_bars':lookback,'available_bars':len(rows),'history_exhausted':len(rows)<lookback,'historical_replay':lookback>1000}


app.mount('/', StaticFiles(directory=ROOT / 'web', html=True), name='web')
