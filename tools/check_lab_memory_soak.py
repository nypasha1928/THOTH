"""293-coin, full-Lab fixture soak. No public network or real orders.

Uses the real bounded cache, batch spool, native indicators, background workers
and chart endpoint. Results describe this synthetic workload, not a long-term
production capacity guarantee or enforced Cloud cgroup limit.
"""
import json,math,os,resource,tempfile,time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from thoth import lab_market
actual_rows=lab_market.rows
from tools.lab_fixtures import install
install()
lab_market.rows=actual_rows
from thoth.timeframes import interval_seconds

def candles(symbol,interval,limit=1000,end=None):
    step=interval_seconds(str(interval));last=int(time.time() if end is None else min(end/1000,time.time()))//step*step
    phase=sum(symbol.encode())/50
    rows=[]
    for i in range(limit):
        stamp=last-(limit-1-i)*step
        o=100+math.sin(stamp/step*.13+phase)*3
        c=100+math.sin((stamp/step+1)*.13+phase)*3
        rows.append(dict(time=stamp,open=o,high=max(o,c)+.2,low=min(o,c)-.2,close=c,volume=100+i*.1))
    return rows
lab_market._PUBLIC.candles=candles

with tempfile.TemporaryDirectory(prefix='thoth-lab-soak-') as root:
    os.environ.update(THOTH_LAB_HOST='lab.example.test',THOTH_LAB_PASSWORD='local-lab-soak-password-only',THOTH_LAB_DATA=root,THOTH_ENABLE_LIVE='0')
    from thoth.lab import app
    from thoth import app as native
    from thoth.models import TestnetSettings
    from fastapi.testclient import TestClient
    symbols=[r['symbol'] for r in json.loads((Path(__file__).resolve().parents[1]/'watchlist.json').read_text()) if r['selectable']][:293]
    assert len(symbols)==293
    native.live.configure(TestnetSettings(strategy='sr_sma_7_50',timeframe='60',symbols=symbols))
    native.live.activate('ENABLE SIMULATED ORDERS',recovery=True)
    started=time.monotonic();chart_reads=0;last_chart=0
    with TestClient(app,base_url='https://lab.example.test') as client:
        assert client.post('/api/login',json={'password':'local-lab-soak-password-only'}).status_code==200
        while time.monotonic()-started<180:
            assert client.get('/healthz').json()['real_orders_enabled'] is False
            health=native.live_feed.health
            if health.get('last_cycle') and len(health.get('symbols',{}))==293:
                if native.live_feed.scan_cycle>last_chart:
                    response=client.get('/api/chart/'+symbols[0]+'?interval=60&include_rsi=true')
                    assert response.status_code==200,response.text[:300]
                    chart_reads+=1;last_chart=native.live_feed.scan_cycle
                if chart_reads>=3:break
            time.sleep(.5)
        state=native.live.snapshot()
        report=dict(symbols=293,strategy=state['config']['strategy'],entries=state['entries'],observed_symbols=len(native.live_feed.health.get('symbols',{})),scan_cycles=native.live_feed.scan_cycle,chart_reads=chart_reads,seconds=round(time.monotonic()-started,2),peak_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),cache=lab_market._candles.info(),real_orders_enabled=state['real_orders_enabled'])
        assert not state['entries'] and not state['real_orders_enabled']
        assert report['observed_symbols']==293 and chart_reads>=3,report
        assert report['peak_rss_mib']<384,report
    print(json.dumps(report,indent=2))
