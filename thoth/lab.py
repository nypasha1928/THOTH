"""Opt-in THOTH Lab entry point. The normal thoth.app entry point is unchanged.

Uses the original native UI/strategies with public market data, local simulated orders, separate state
and the native Fed-calendar / opt-in phone-push services. Never import this after an ordinary trading app in-process.
"""
import json,os,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def bootstrap():
    if any(name in sys.modules for name in ('thoth.app','thoth.auth','thoth.testnet')):
        raise RuntimeError('Lab requires its own process; native app already imported')
    if any(name.startswith('THOTH_BYBIT') or name in ('THOTH_DB','THOTH_PASSWORD','THOTH_PASSWORD_FILE','THOTH_PUBLIC_HOST') for name in os.environ):
        raise RuntimeError('Production credentials/configuration are forbidden in THOTH Lab')
    if any(os.environ.get(key,'0')!='0' for key in ('THOTH_ENABLE_LIVE','THOTH_ENABLE_TESTNET','THOTH_ALLOW_UNVERIFIED_LIVE')):
        raise RuntimeError('Real execution flags are forbidden in THOTH Lab')
    host=os.environ.get('THOTH_LAB_HOST','')
    if not host or len(host)>253 or '.' not in host or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part) for part in host.split('.')):
        raise RuntimeError('THOTH_LAB_HOST must be an exact lowercase DNS hostname')
    if host in ('app.thothtrade.com','review.thothtrade.com'):
        raise RuntimeError('Lab must have its own hostname')
    from . import credentials
    password=credentials.runtime_secret('THOTH_LAB_PASSWORD')
    if not 16<=len(password)<=256:raise RuntimeError('Lab requires its own password of 16 to 256 characters')
    directory=Path(os.environ.get('THOTH_LAB_DATA',str(ROOT/'.lab-runtime'))).resolve()
    forbidden=(ROOT/'data',Path('/app/data'),Path('/opt/thoth'),Path('/opt/thoth-customer-review'))
    if any(directory==p or p in directory.parents for p in forbidden):raise RuntimeError('Lab cannot use an existing trading/customer data directory')
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    receipt=directory/'lab-runtime.json'
    if receipt.exists():
        if json.loads(receipt.read_text()).get('mode')!='simulated-only':raise RuntimeError('Lab data receipt mismatch')
    elif any(directory.iterdir()):raise RuntimeError('Refusing to adopt a nonempty directory without a Lab receipt')
    receipt.write_text(json.dumps(dict(mode='simulated-only',data_schema=1,authentication_required=True))+'\n')
    os.environ['THOTH_DB']=str(directory/'account.sqlite')
    os.environ['THOTH_PUBLIC_HOST']=host
    os.environ['THOTH_ENABLE_LIVE']='0';os.environ['THOTH_ALLOW_UNVERIFIED_LIVE']='0'
    def lab_secret(name):
        if name=='THOTH_PASSWORD':return password
        if name.startswith('THOTH_BYBIT'):return 'lab-synthetic'
        return ''
    credentials.runtime_secret=lab_secret

    from . import market,lab_market,lab_runtime,production
    lab_runtime._DIRECTORY=directory
    production.ProductionClient=lab_runtime.LabClient
    production.ProductionSupervisor=lab_runtime.LabSupervisor
    # Any accidentally constructed real SDK client remains read-only. The local
    # simulator overrides request() and cannot reach this network implementation.
    from .bybit_testnet import TestnetClient
    original_request=TestnetClient.request
    def public_only(client,method,path,params,private=False):
        if private or method!='GET' or not path.startswith('/v5/market/'):
            raise RuntimeError('Real exchange/account operations are blocked in THOTH Lab')
        return original_request(client,method,path,params,private=False)
    TestnetClient.request=public_only
    # Keep native opt-in Web Push delivery; label Lab notifications so they
    # cannot be mistaken for live-account alerts on a tester's phone.
    from . import push_notifications
    NativePush=push_notifications.PushNotifications
    class LabPush(NativePush):
        @staticmethod
        def label_payload(payload):
            result=dict(payload)
            result['title']='THOTH Lab · '+re.sub(r'\bLIVE\b','SIMULATED',str(result.get('title','Account alert')))
            result['body']=re.sub(r'\bLIVE\b','SIMULATED',str(result.get('body',''))).replace('Live ','Simulated ')
            return result
        def _send(self,value,payload):return super()._send(value,self.label_payload(payload))
        def status(self):
            result=super().status()
            result['recent_pauses']=[dict(row,**self.label_payload({k:row[k] for k in ('title','body') if k in row})) for row in result['recent_pauses']]
            return result
    push_notifications.PushNotifications=LabPush
    from . import app as native
    from .lab_packets import CandlePackets
    OriginalFeedAdapter=native.FeedAdapter
    class LabFeedAdapter(OriginalFeedAdapter):
        def download_buffer(self):return CandlePackets(directory/'market-packets')
    native.FeedAdapter=LabFeedAdapter
    from . import testnet_feed
    testnet_feed.FeedAdapter=LabFeedAdapter
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import JSONResponse
    assets=directory/'assets';assets.mkdir(exist_ok=True)
    for source in (ROOT/'web').rglob('*'):
        if not source.is_file():continue
        target=assets/source.relative_to(ROOT/'web');target.parent.mkdir(parents=True,exist_ok=True)
        data=source.read_bytes()
        if source.suffix in ('.html','.js','.css','.webmanifest'):
            text=data.decode()
            text=re.sub(r'\bLIVE\b','SIMULATED',text)
            text=re.sub(r'\bREAL\b','SYNTHETIC',text)
            text=re.sub(r'\bLive\b','Simulated',text)
            text=text.replace('real funds','synthetic funds').replace('real orders','simulated orders')
            text=text.replace('mode.toUpperCase()',"'SIMULATED'")
            text=text.replace("textContent='Loading '+'SIMULATED'+' candles…'","textContent='Loading public market candles…'")
            text=text.replace('Simulated price','Public market price').replace('SIMULATED candles','Public market candles')
            text=text.replace('Confirmed Bybit realized P&amp;L','Simulated realized P&amp;L')
            text=text.replace('Fees and funding follow Bybit’s closed-P&amp;L reporting.','Synthetic fills omit fees, funding, slippage and liquidation; results are development fixtures.')
            text=text.replace('r.live_ready','r.simulation_ready').replace('r.live_entries_armed','r.simulation_entries_armed')
            if source.name=='app.js':
                text=re.sub(r"\$\('start'\)\.onclick=async[^\n]*", "$('start').onclick=async()=>{if(dirty){message('Save your settings before starting simulated entries.');location.hash='#settings';showPage();return;}const button=$('start');if(button.disabled)return;button.disabled=true;try{updateAccount(await api('live/activate','POST',{confirmation:'ENABLE SIMULATED ORDERS'}));render();showReadiness();message('Simulated entries enabled. No real orders are available.')}catch(e){message(e.message)}finally{button.disabled=Boolean(lv.entries)}};", text, count=1)
            if source.name=='pages.js':
                text=text.replace("document.title='THOTH · '","document.title='THOTH Lab · '")
            if source.name=='index.html':
                text=text.replace('<label>Dedicated USDT-only account<input type="checkbox" id="dedicated"></label>','<input type="checkbox" id="dedicated" hidden>')
                text=re.sub(r'<title>.*?</title>','<title>THOTH Lab · Simulated trading</title>',text)
                text=text.replace('Enable SIMULATED orders — SYNTHETIC FUNDS','Enable simulated trading')
                text=text.replace('then press Enable SIMULATED.','then press Enable simulated trading.')
                text=text.replace('>Enable SIMULATED</button>','>Enable simulated trading</button>')
                text=text.replace('<body>','<body><aside role="status" style="padding:12px;background:#713f12;color:white;text-align:center">THOTH LAB · Public market data and local simulated orders · No real funds or payments · Shared test account</aside>')
            data=text.encode()
        target.write_bytes(data)
    for route in native.app.router.routes:
        if getattr(route,'path',None)=='':route.app=StaticFiles(directory=assets,html=True)
    def replace_route(path,endpoint):
        index=next(i for i,r in enumerate(native.app.router.routes) if getattr(r,'path',None)==path)
        native.app.router.routes.pop(index);native.app.add_api_route(path,endpoint,methods=['GET'])
        native.app.router.routes.insert(index,native.app.router.routes.pop())
    def health():return dict(status='ok',application='THOTH Lab',execution='simulated-only',chart_data='public_exchange',strategy_data='public_exchange',fed_calendar_enabled=True,phone_push_enabled=True,real_orders_enabled=False,payments_enabled=False)
    replace_route('/healthz',health)
    def readiness():
        result=native.readiness()
        return result|dict(execution='simulated-only',simulation_ready=result['live_ready'],simulation_entries_armed=result['live_entries_armed'],live_ready=False,live_entries_armed=False,real_orders_enabled=False,unverified_live_allowed=False)
    replace_route('/api/readiness',readiness)
    from functools import wraps
    @wraps(native.chart)
    def lab_chart(*args,**kwargs):
        return native.chart(*args,**kwargs)|dict(source='Bybit public market data · simulated execution',data_source='public_exchange')
    replace_route('/api/chart/{symbol}',lab_chart)
    @native.app.middleware('http')
    async def lab_headers(request,call_next):
        response=await call_next(request)
        response.headers['X-THOTH-Execution']='simulated-only'
        if (cookie:=response.headers.get('set-cookie')) and cookie.startswith('thoth_session='):
            if not any(x.strip().lower()=='secure' for x in cookie.split(';')):response.headers['set-cookie']=cookie+'; Secure'
        return response
    native.app.state.lab=True
    return native.app


app=bootstrap()
