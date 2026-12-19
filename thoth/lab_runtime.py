"""Original native account engine, connected only to Lab's local simulator."""
from pathlib import Path
import re
from .testnet import TestnetSupervisor
from .lab_exchange import LabExchange

_DIRECTORY=None
_EXCHANGE=None


def exchange():
    global _EXCHANGE
    if _DIRECTORY is None:raise RuntimeError('Lab bootstrap required')
    if _EXCHANGE is None:_EXCHANGE=LabExchange(_DIRECTORY/'simulator.sqlite')
    return _EXCHANGE


def LabClient(*args,**kwargs):return exchange()


class LabSupervisor(TestnetSupervisor):
    def __init__(self,path,**unused):
        self.allow_unverified=True  # Permits only the local synthetic protocol.
        super().__init__(path,enabled=True,password_configured=True,client_factory=LabClient,
            credentials=lambda:('lab-synthetic','lab-synthetic'),environment='live')
        self.confirmation='ENABLE SIMULATED ORDERS';self.label='SIMULATED'
        if not self.state['config']['dedicated_account']:
            self.state['config']['dedicated_account']=True;self.save()
        self._sync_margin()

    def _sync_margin(self):
        exchange().margin_mode='ISOLATED_MARGIN' if self.state['config']['margin_mode']=='isolated' else 'REGULAR_MARGIN'

    def configure(self,cfg):
        result=super().configure(cfg.model_copy(update={'dedicated_account':True}));self._sync_margin();return result

    def snapshot(self):
        result=super().snapshot()
        simulator=exchange()
        with simulator.lock:
            result['simulated_balance']=float(simulator.s['balance'])
            if result.get('equity') is None and not simulator.s['active']:
                result['equity']=float(simulator.s['balance'])
        def label(value):return re.sub(r'\bLIVE\b','SIMULATED',str(value)).replace('Live ','Simulated ')
        result['reason']=label(result.get('reason',''))
        result['events']=[dict(event,message=label(event.get('message',''))) for event in result.get('events',[])]
        return result|dict(lab=True,execution_mode='simulated-only',data_source='public_exchange',
                           real_orders_enabled=False,payments_enabled=False,live_supported=False,
                           unverified_live_allowed=False)
