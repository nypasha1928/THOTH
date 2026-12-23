"""Durable TESTNET submission journal; deliberately not wired to app controls.

One process per journal. Persist intent before sending; any interrupted or
ambiguous submission is reconciled rather than resubmitted. Account-level risk,
permission/margin preflight and an activation flow must wrap this component
before it can be connected to an actual testnet account.
"""

from .database import connect
import json
import sqlite3
import threading
import time
from pathlib import Path

from .bybit_testnet import AmbiguousOrder, BybitError, dec, stop_price
from .diagnostics import protection_details


class ExecutionJournal:
    def __init__(self, path, client, environment='testnet',clock=time.time):
        expected={'testnet':'https://api-testnet.bybit.com','live':'https://api.bybit.com'}.get(environment)
        if expected is None or client.BASE != expected:
            raise ValueError('Exchange endpoint does not match the explicitly selected environment')
        self.client=client
        self.clock=clock
        self.path=str(path)
        self.lock=threading.RLock()
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS execution (link TEXT PRIMARY KEY, payload TEXT NOT NULL, phase TEXT NOT NULL, stop_dollars TEXT, instrument TEXT, result TEXT NOT NULL)')

    def db(self):
        return connect(self.path,timeout=15)

    @staticmethod
    def _decode(row):
        record=dict(row)
        for key in ('payload','result','instrument'):
            record[key]=json.loads(record[key]) if record[key] is not None else None
        return record

    def records(self):
        # One snapshot query; never open a new connection for every old order.
        with self.db() as db:
            db.row_factory=sqlite3.Row
            rows=db.execute('SELECT * FROM execution ORDER BY rowid').fetchall()
        return [self._decode(row) for row in rows]

    def get(self, link):
        with self.db() as db:
            db.row_factory=sqlite3.Row
            row=db.execute('SELECT * FROM execution WHERE link=?',(link,)).fetchone()
        if row is None:raise ValueError('Unknown execution identifier')
        return self._decode(row)

    def update(self,link,phase,result=None):
        # Results are curated local metadata, never a raw upstream account response.
        with self.db() as db:
            previous=db.execute('SELECT result FROM execution WHERE link=?',(link,)).fetchone()
            result=dict(result or {})
            old=json.loads(previous[0]) if previous else {}
            if 'protection_error' in old:result.setdefault('protection_error',old['protection_error'])
            if 'entry_timing' in old:result.setdefault('entry_timing',old['entry_timing'])
            if 'trailing_checkpoint' in old:result.setdefault('trailing_checkpoint',old['trailing_checkpoint'])
            db.execute('UPDATE execution SET phase=?, result=? WHERE link=?',
                       (phase,json.dumps(result or {}),link))
        return self.get(link)

    def checkpoint_trailing(self,link,checkpoint):
        """Persist ATR config/ratchet/stop intent without changing execution phase."""
        with self.lock,self.db() as db:
            row=db.execute('SELECT result FROM execution WHERE link=?',(link,)).fetchone()
            if row is None:raise ValueError('Unknown trailing position identity')
            result=json.loads(row[0]);result['trailing_checkpoint']=checkpoint
            db.execute('UPDATE execution SET result=? WHERE link=?',(json.dumps(result,allow_nan=False),link))

    def record_timing(self,link,**values):
        """Best effort numeric metadata; never alter phase or retry a network write."""
        from .entry_diagnostics import number
        try:
            with self.db() as db:
                row=db.execute('SELECT result FROM execution WHERE link=?',(link,)).fetchone()
                if not row:return
                result=json.loads(row[0]);timing=result.setdefault('entry_timing',{})
                for key,value in values.items():
                    value=number(value)
                    if value is not None and value>0:timing.setdefault(key,value)
                db.execute('UPDATE execution SET result=? WHERE link=?',(json.dumps(result),link))
        except Exception:pass  # Diagnostics must not interrupt protection/settlement.

    def submit(self,payload,stop_dollars=None,instrument=None,entry_guard=None):
        with self.lock:
            link=payload.get('orderLinkId')
            if not link or not payload.get('symbol'):raise ValueError('Missing execution identity')
            if not self.client.armed:raise BybitError('Testnet execution is not armed')
            if not payload.get('reduceOnly') and (stop_dollars is None or dec(stop_dollars)<=0 or not instrument):
                raise ValueError('Entry requires a protective dollar stop and instrument metadata')
            with self.db() as db:
                db.execute('BEGIN IMMEDIATE')
                existing=db.execute('SELECT payload FROM execution WHERE link=?',(link,)).fetchone()
                if existing:
                    if json.loads(existing[0])!=payload:raise ValueError('Identifier reused for a different order')
                else:
                    unresolved=db.execute("SELECT 1 FROM execution WHERE phase IN ('prepared','unknown','submitted','partial','stop_error','mismatch') LIMIT 1").fetchone()
                    if unresolved and not payload.get('reduceOnly'):raise ValueError('Resolve outstanding execution before another submission')
                    db.execute('INSERT INTO execution VALUES(?,?,?,?,?,?)',(link,json.dumps(payload),'prepared',
                        str(stop_dollars) if stop_dollars is not None else None,json.dumps(instrument), '{}'))
            if existing:
                return self.poll(link)  # Never submit an existing intent again.
            if not payload.get('reduceOnly'):self.record_timing(link,submit_started_at=self.clock())
            try:
                response=self.client.submit(payload,entry_guard=entry_guard) if entry_guard is not None else self.client.submit(payload)
            except AmbiguousOrder:
                return self.update(link,'unknown',{'reason':'Submission outcome unknown; reconcile before continuing'})
            except BybitError as exc:
                return self.update(link,'rejected',{'reason':'Exchange rejected submission','exchange_code':exc.code})
            except Exception:
                return self.update(link,'unknown',{'reason':'Submission interrupted; reconcile before continuing'})
            if response['state']=='not_submitted':
                return self.update(link,'cancelled',{'reason':response['reason'],'not_submitted':True})
            if not payload.get('reduceOnly'):self.record_timing(link,acknowledged_at=self.clock())
            if response['state']=='reconciled':
                return self.poll(link)
            return self.update(link,'submitted',{'reason':'Accepted is not filled'})

    def poll(self,link):
        with self.lock:
            record=self.get(link)
            if record['phase'] in ('protected','closed','rejected','cancelled'):
                return record
            payload=record['payload'];symbol=payload['symbol']
            try:
                order=self.client.reconcile(symbol,link)
            except Exception:
                return self.update(link,'unknown',{'reason':'Reconciliation unavailable'})
            if not order:
                # A missing response is not proof that no order was submitted.
                return self.update(link,'unknown',{'reason':'Order not found; investigate history before any resubmission'})
            if not payload.get('reduceOnly'):
                from .entry_diagnostics import number
                created=number(order.get('createdTime'));updated=number(order.get('updatedTime'))
                self.record_timing(link,exchange_created_at=created/1000 if created else None,
                    first_exchange_update_at=updated/1000 if updated else None)
            status=order.get('orderStatus')
            try:
                qty=dec(order.get('cumExecQty','0'))
                if not qty.is_finite() or qty<0:raise ValueError()
            except Exception:
                return self.update(link,'unknown',{'reason':'Invalid exchange fill metadata'})
            terminal=status in ('Filled','Cancelled','PartiallyFilledCanceled','Rejected','Deactivated')
            if qty>0 and not payload.get('reduceOnly'):
                self.record_timing(link,fill_observed_at=self.clock())
            if qty==0:
                return self.update(link,'cancelled' if terminal else 'submitted',{'exchange_status':status})
            if not terminal:
                # Cancel any remainder, then reconcile the final fill before sizing its stop.
                try:
                    self.client.request('POST','/v5/order/cancel',dict(category='linear',symbol=symbol,orderLinkId=link),private=True)
                except Exception:
                    return self.update(link,'unknown',{'reason':'Partial-fill cancellation not confirmed'})
                return self.update(link,'partial',{'reason':'Remainder cancel requested; final fill reconciliation required'})
            try:
                positions=self.client.request('GET','/v5/position/list',dict(category='linear',symbol=symbol),private=True)['list']
                active=[p for p in positions if dec(p.get('size','0'))!=0]
            except Exception:
                return self.update(link,'unknown',{'reason':'Cannot verify exchange position'})
            if payload.get('reduceOnly'):
                # A reduce-only order fill does not prove the whole position is flat.
                if active:return self.update(link,'mismatch',{'reason':'Close filled but exchange position is still open'})
                return self.update(link,'closed',{'exchange_status':status,'filled_qty':str(qty)})
            if len(active)!=1 or active[0].get('side')!=payload['side'] or active[0].get('positionIdx')!=0 or dec(active[0]['size'])!=qty:
                return self.update(link,'mismatch',{'reason':'Position differs from owned one-way fill; manual reconciliation required'})
            stage='validate_protection';check='entry_price'
            values=dict(filled_qty=qty,stop_dollars=record['stop_dollars'])
            try:
                entry=dec(active[0]['avgPrice'])
                values['entry']=entry
                if not entry.is_finite() or entry<=0:raise ValueError()
                check='filled_margin'
                leverage=dec(active[0].get('leverage') or '0')
                values['leverage']=leverage
                if leverage>0:values['filled_margin']=entry*qty/leverage
                if leverage>0 and dec(record['stop_dollars'])>=entry*qty/leverage:
                    raise ValueError('Partial fill margin is too small for requested dollar stop')
                check='stop_price'
                values['tick_size']=record['instrument']['priceFilter']['tickSize']
                expected_stop=dec(stop_price('Long' if payload['side']=='Buy' else 'Short',entry,qty,record['stop_dollars'],record['instrument']['priceFilter']['tickSize']))
                values['expected_stop']=expected_stop
                check='liquidation_boundary'
                liquidation=dec(active[0].get('liqPrice') or '0')
                values['liquidation_price']=liquidation
                if liquidation>0 and ((payload['side']=='Buy' and expected_stop<=liquidation) or (payload['side']=='Sell' and expected_stop>=liquidation)):
                    raise ValueError('Stop is beyond liquidation')
                # Initial entries already attach a stop. Verify it before
                # attempting an update; unchanged stops are not a failure.
                check='existing_stop'
                values['reported_stop']=active[0].get('stopLoss','0')
                if dec(active[0].get('stopLoss','0'))==expected_stop:
                    return self.update(link,'protected',{'exchange_status':status,'filled_qty':str(qty),'protection_source':'existing_exchange_stop'})
                stage='attach_protection';check='attach_stop'
                try:
                    self.client.attach_stop(symbol,'Long' if payload['side']=='Buy' else 'Short',
                        entry,qty,record['stop_dollars'],record['instrument'])
                except BybitError as exc:
                    if exc.code!=34040:raise
                    # Not-modified acknowledgement is accepted only after the
                    # owned position's stop is verified by a separate read.
                stage='verify_protection';check='verify_stop'
                # Re-read after acknowledgement: verify the exchange actually reports a stop.
                confirmed=self.client.request('GET','/v5/position/list',dict(category='linear',symbol=symbol),private=True)['list']
                matching=[p for p in confirmed if p.get('positionIdx')==0 and p.get('side')==payload['side'] and dec(p.get('size','0'))==qty]
                expected=dec(stop_price('Long' if payload['side']=='Buy' else 'Short',entry,qty,record['stop_dollars'],record['instrument']['priceFilter']['tickSize']))
                if len(matching)==1:values['reported_stop']=matching[0].get('stopLoss','0')
                if len(matching)!=1 or dec(matching[0].get('stopLoss','0'))!=expected:
                    raise ValueError('Expected stop not confirmed')
            except Exception as exc:
                return self.update(link,'stop_error',{'reason':'Protective stop unconfirmed; block new submissions and investigate immediately','protection_error':protection_details(exc,stage,check,values)})
            return self.update(link,'protected',{'exchange_status':status,'filled_qty':str(qty)})
