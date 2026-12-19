# Local exchange protocol adapted from THOTH-customer commit 057c223.
# Public marks/candles feed local simulated fills; there is no real order transport.
"""Synthetic account protocol, backed only by this preview's own SQLite file."""
import json
import sqlite3
import time
import threading
from copy import deepcopy
from thoth.bybit_testnet import TestnetClient,BybitError
from . import lab_market as market
WARMUP=210
BASE=0
ALL_THRESHOLDS={}
def candles(symbol):return market.rows(symbol,'60',420)

class PaperExchange(TestnetClient):
    """Implements only the local account protocol used by the pinned engine."""
    def __init__(self, path):
        def deny(*args, **kwargs):
            raise RuntimeError('Paper simulator has no network transport')
        super().__init__('synthetic', 'synthetic', armed=True, transport=deny)
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS simulator(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)')
            row = db.execute('SELECT payload FROM simulator WHERE id=1').fetchone()
        self.s = json.loads(row[0]) if row else dict(index=WARMUP, balance=250., active={}, orders={}, closed=[], prices={})
        self.save()

    def save(self):
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT OR REPLACE INTO simulator VALUES(1,?)', (json.dumps(self.s, allow_nan=False),))

    def now(self):
        return getattr(self, 'clock_override', None) or BASE + self.s['index'] * 3600 + 5

    def instrument(self, symbol):
        return dict(symbol=symbol, status='Trading', contractType='LinearPerpetual', settleCoin='USDT',
                    lotSizeFilter=dict(qtyStep='.000001', minOrderQty='.000001', minNotionalValue='5', maxMktOrderQty='100000000'),
                    priceFilter=dict(tickSize='.00000001'), leverageFilter=dict(minLeverage='1', maxLeverage='100', leverageStep='1'))

    def request(self, method, path, params, private=False):
        s = self.s
        if path == '/v5/user/query-api':
            return dict(userID='thoth-lab-only', readOnly=0, permissions={'Wallet': [], 'ContractTrade': ['Order', 'Position']})
        if path == '/v5/account/info':
            return dict(marginMode='ISOLATED_MARGIN', unifiedMarginStatus=5)
        if path == '/v5/account/wallet-balance':
            pnl = sum((s['prices'][sym]-float(p['avgPrice']))*float(p['size'])*(1 if p['side']=='Buy' else -1) for sym,p in s['active'].items())
            return {'list': [{'coin': [dict(coin='USDT', equity=str(s['balance']+pnl), walletBalance=str(s['balance']), spotBorrow='0')]}]}
        if path == '/v5/account/transaction-log': return {'list': []}
        if path == '/v5/position/list':
            return {'list': [dict(p, symbol=sym, markPrice=str(s['prices'][sym]),
                                 unrealisedPnl=str((s['prices'][sym]-float(p['avgPrice']))*float(p['size'])*(1 if p['side']=='Buy' else -1)))
                             for sym,p in s['active'].items() if params.get('symbol',sym)==sym]}
        if path in ('/v5/order/realtime', '/v5/order/history'):
            rows = [s['orders'][params['orderLinkId']]] if params.get('orderLinkId') in s['orders'] else []
            if not params.get('orderLinkId'): rows = [o for o in s['orders'].values() if o['orderStatus']=='New']
            return {'list': deepcopy(rows)}
        if path == '/v5/market/kline':
            rows = candles(params['symbol'])[:s['index']]
            return {'list': [[str(r['time']*1000), *[str(r[k]) for k in ('open','high','low','close','volume')]] for r in reversed(rows[-int(params['limit']):])]}
        if path == '/v5/market/tickers': return {'list': [dict(lastPrice=str(s['prices'][params['symbol']]))]}
        if path == '/v5/position/set-leverage':
            s.setdefault('leverages', {})[params['symbol']]=str(params['buyLeverage'])
            self.save()
            return {}
        if path == '/v5/order/create':
            link = params['orderLinkId']
            if link in s['orders']: raise BybitError('Duplicate simulated intent')
            s['orders'][link] = dict(params, orderId=link, orderStatus='New', cumExecQty='0', createdTime=str(int(self.now()*1000)))
            self.save()
            return {'orderId': link}
        if path == '/v5/order/cancel':
            if params['orderLinkId'] in s['orders'] and s['orders'][params['orderLinkId']]['orderStatus']=='New':
                s['orders'][params['orderLinkId']]['orderStatus']='Cancelled'
            self.save()
            return {}
        if path == '/v5/position/trading-stop':
            for key in ('stopLoss','takeProfit'):
                if key in params: s['active'][params['symbol']][key] = params[key]
            self.save()
            return {}
        if path == '/v5/position/closed-pnl':
            return {'list': [r for r in s['closed'] if r['symbol']==params['symbol'] and params['startTime']<=int(r['createdTime'])<=params['endTime']]}
        raise RuntimeError('Unsupported simulator operation: '+path)

    def fill_pending(self):
        for link, order in list(self.s['orders'].items()):
            if order['orderStatus'] != 'New': continue
            sym=order['symbol']; price=self.s['prices'][sym]; qty=float(order['qty'])
            if order['reduceOnly']:
                self.close_position(sym, link)
            else:
                self.s['active'][sym]=dict(size=str(qty), side=order['side'], positionIdx=0,
                    avgPrice=str(price), stopLoss=order.get('stopLoss','0'), takeProfit=order.get('takeProfit','0'), liqPrice='0', leverage=self.s.get('leverages',{}).get(sym,'20'))
            order.update(orderStatus='Filled', cumExecQty=str(qty), avgPrice=str(price))
        self.save()

    def close_position(self, symbol, identity):
        p=self.s['active'].pop(symbol, None)
        if p is None: return
        pnl=(self.s['prices'][symbol]-float(p['avgPrice']))*float(p['size'])*(1 if p['side']=='Buy' else -1)
        self.s['balance']+=pnl
        self.s['closed'].append(dict(orderId=identity, symbol=symbol, closedSize=p['size'], closedPnl=str(pnl),
                                    execType='Trade', createdTime=str(int(self.now()*1000))))



class LabExchange(PaperExchange):
    # Native account engine uses this value only as an environment consistency
    # check. request() below never invokes TestnetClient.request or its transport.
    BASE='https://api.bybit.com'
    def __init__(self,path):
        self.lock=threading.RLock()
        super().__init__(path)
    def now(self):return time.time()
    def instrument(self,symbol):return market.instrument(symbol)
    def request(self,method,path,params,private=False):
        if path=='/v5/market/kline':
            end=int(params['end'])/1000 if params.get('end') else None
            data=market.rows(params['symbol'],str(params['interval']),int(params.get('limit',1000)),end)
            return {'list':[[str(r['time']*1000),*[str(r[k]) for k in ('open','high','low','close','volume')]] for r in reversed(data)]}
        with self.lock:
            pending={o['symbol'] for o in self.s['orders'].values() if o['orderStatus']=='New'}
            needed=set(self.s['active'])|pending
            if path=='/v5/market/tickers':needed.add(params['symbol'])
        marks=market.public_marks() if needed and path!='/v5/order/create' else None
        with self.lock:
            now=self.now()
            if marks is not None:
                for sym in needed:
                    if sym not in marks:raise ValueError('Public mark unavailable for '+sym)
                    self.s['prices'][sym]=marks[sym]
            # Market orders fill on the next reconciliation request. Stop/TP
            # fills use the current synthetic mark (no exchange fidelity claim).
            if path!='/v5/order/create':self.fill_pending()
            for sym,p in list(self.s['active'].items()):
                mark=self.s['prices'][sym];buy=p['side']=='Buy'
                stop=float(p.get('stopLoss') or 0);take=float(p.get('takeProfit') or 0)
                if (stop and (mark<=stop if buy else mark>=stop)) or (take and (mark>=take if buy else mark<=take)):
                    self.close_position(sym,'simulated-protection-'+str(now))
                    self.save()
            if path=='/v5/account/info':
                return dict(marginMode=getattr(self,'margin_mode','ISOLATED_MARGIN'),unifiedMarginStatus=5)
            result=super().request(method,path,params,private)
            if path=='/v5/account/wallet-balance':
                coin=result['list'][0]['coin'][0]
                coin['unrealisedPnl']=str(float(coin['equity'])-float(coin['walletBalance']))
                coin['borrowAmount']='0'
            return result
