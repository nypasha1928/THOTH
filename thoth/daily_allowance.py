"""Explicit, flat-only daily allowance reset. No orders or auto-activation."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import hashlib,hmac,json,math,secrets
from pydantic import BaseModel,ConfigDict,Field
from .account_risk import start_daily_period
from .models import TestnetSettings


class DailyAllowanceReset(BaseModel):
    model_config=ConfigDict(extra='forbid')
    token:str=Field(min_length=16,max_length=128)


def _basis(state):
    risk=state['risk']
    value=dict(config=state['config'],account=state.get('account_binding'),
        risk={k:risk.get(k) for k in ('day','baseline','baseline_ms','peak','peak_ms','loss_used','daily_stop','baseline_required','portfolio_stop','pause_until')},
        status=state['status'],flatten=state.get('flatten_reason'),reset=(state.get('daily_allowance_resets') or [{}])[-1].get('id'))
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def _flat_equity(service):
    state=service.state=service.load()
    if state['entries']:raise ValueError('Pause new entries before resetting daily allowance')
    if not service.client or not state['management'] or not service.journal:
        raise ValueError('Connect account risk management before resetting daily allowance')
    if state['status'] not in ('paused','running','daily_stop','baseline_required','cooldown'):
        raise ValueError('Resolve the other account protection or connection lock first')
    if state['risk'].get('portfolio_stop') or state.get('flatten_reason') or state.get('schedule_exit',{}).get('active'):
        raise ValueError('Resolve pending account exits or other protection locks first')
    if any(state.get(key) for key in ('pending_signals','reversals','delayed_30m')):
        raise ValueError('Wait for queued entry/exit operations to settle')
    if service.positions() or state['owned']:
        raise ValueError('Close all positions and reconcile results before resetting daily allowance')
    if any(row['phase'] not in ('closed','cancelled','rejected') for row in service.journal.records()):
        raise ValueError('Resolve all orders before resetting daily allowance')
    if any(row.get('orderStatus') in ('New','PartiallyFilled','Untriggered','Triggered','PendingCancel') for row in service.pages('/v5/order/realtime',dict(category='linear',settleCoin='USDT'),50)):
        raise ValueError('Cancel or settle outstanding account orders before resetting daily allowance')
    equity=service.wallet()
    if not math.isfinite(equity) or equity<=0:raise ValueError('A verified positive account equity is required')
    # The supervisor lock prevents its own new orders; repeat the exchange read
    # to catch outside changes while the wallet request was in flight.
    if service.positions():raise ValueError('Account changed; all positions must remain closed')
    return equity


def preview(service):
    with service.lock:
        equity=_flat_equity(service);now=service.clock()
        cfg=TestnetSettings(**service.state['config'])
        token=secrets.token_urlsafe(32)
        service._daily_reset_pending=dict(token=token,expires=now+30,equity=equity,basis=_basis(service.state),day=datetime.fromtimestamp(now,timezone.utc).date())
        next_day=(datetime.fromtimestamp(now,timezone.utc)+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
        return dict(token=token,expires_at=now+30,current_equity=equity,daily_loss_pct=cfg.daily_loss_pct,
            new_allowance=equity*cfg.daily_loss_pct/100,previous_baseline=service.state['risk'].get('baseline'),
            previous_used=service.state['risk'].get('loss_used'),next_automatic_reset_utc=next_day.isoformat(),
            entries_will_remain_paused=True,flat_required=True)


def reset(service,token):
    with service.lock:
        pending=getattr(service,'_daily_reset_pending',None)
        if not pending or not hmac.compare_digest(token,pending['token']) or service.clock()>pending['expires']:
            raise ValueError('Reset confirmation expired or already used; review the allowance again')
        equity=_flat_equity(service)
        if datetime.fromtimestamp(service.clock(),timezone.utc).date()!=pending['day'] or _basis(service.state)!=pending['basis'] or abs(equity-pending['equity'])>1e-8:
            raise ValueError('Account/settings changed; review the new allowance before resetting')
        state=service.state;now=service.clock();cfg=TestnetSettings(**state['config'])
        previous=deepcopy(state['risk'])
        start_daily_period(state['risk'],equity,cfg,now)
        # Keep the shared transfer ledger: weekly/equity protections still use it.
        # Daily accounting filters it using the new baseline_ms.
        state['daily_resume_intent']=False
        state.update(entries=False,equity=equity,last_monitor=now,
            status='cooldown' if state['status']=='cooldown' else 'paused',
            reason='Daily allowance manually reset; new entries remain paused')
        record=dict(id=hashlib.sha256(token.encode()).hexdigest(),time=now,day=state['risk']['day'],
            previous_baseline=previous.get('baseline'),previous_peak=previous.get('peak'),
            previous_loss_used=previous.get('loss_used'),previous_daily_stop=previous.get('daily_stop'),
            new_baseline=equity,new_allowance=state['risk']['loss_allowance'],daily_loss_pct=cfg.daily_loss_pct)
        state['daily_allowance_resets']=(state.get('daily_allowance_resets',[])+[record])[-100:]
        service.event('Daily allowance manually reset while flat: baseline '+format(equity,'.2f')+' USDT, allowance '+format(state['risk']['loss_allowance'],'.2f')+' USDT. Automatic UTC rollover retained; entries paused.')
        service.save();service._daily_reset_pending=None
        return service.snapshot()
