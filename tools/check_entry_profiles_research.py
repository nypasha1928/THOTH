"""Optional research parity, requires numpy and the archived inputs passed explicitly."""
import sys,json,importlib.util
from pathlib import Path
import numpy as np
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from thoth.models import TestnetSettings
from thoth import entry_profiles as native
import argparse
parser=argparse.ArgumentParser(description='Optional equivalence check against retained research arrays; no orders or tuning.')
parser.add_argument('--cache',type=Path,required=True);parser.add_argument('--research-signals',type=Path,required=True)
args=parser.parse_args()
spec=importlib.util.spec_from_file_location('research',args.research_signals);r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
base=args.cache;ctx=json.loads((base/'context.json').read_text());start=ctx['start'];checks=0;events=0
with np.load(base/'arrays.npz') as z:
 for symbol in ctx['symbols']:
  a={k:z[symbol+'__'+k] for k in ['op','hi','lo','cl']}
  higher_context=r.sma_context(r.bars(a,60))
  for step in (15,30):
   bars=r.bars(a,step);context=r.sma_context(bars)
   for i in range(200,len(bars)):
    bar=bars[i];side=context[bar['end']]['side'];actual=native.cross(bars[i-200:i+1],50,200)
    assert actual==('Long' if side==1 else 'Short' if side==-1 else None)
    if side:
     higher=[x for x in higher_context.values() if x['end']<=bar['end']][-201:]
     if len(higher)>=201:
      last=higher[-1];expected=side*(last['close']-last['slow'])>0 and side*(last['slow']-last['previous_slow'])>0
      assert native.alignment(higher,200,actual)==expected
  source=r.bars(a,30);lower=r.bars(a,5);expected=r.structure(source);machine=native.StructureState()
  def convert(b):return dict(time=start+b['start']*60,**{k:b[k] for k in ['open','high','low','close']},volume=0.)
  for b in source:
   actual=machine.step(convert(b));want=expected[b['end']]['choch'];assert bool(actual)==bool(want),(symbol,b,actual,want)
   if want:
    assert actual=={**{k:want[k] for k in ['level','invalidation','source_j','sweep']},'side':'Long' if want['side']==1 else 'Short'},symbol
    events+=1
   checks+=1
  # Trigger parity: historical triggers are consumed internally, including outside entry hours.
  cfg=TestnetSettings(strategy=native.SWEEP,symbols=[symbol],entry_profile_preset_applied=True,timeframe='30')
  observed=[];reject=native.rejection
  def record(row,level,side):
   ok=reject(row,level,side)
   if ok:observed.append((int((row['time']+300-start)//60),1 if side=='Long' else -1))
   return ok
  # Research deliberately excludes final decision at n; use same endpoint.
  n=len(a['cl']);src=[convert(b) for b in source if b['end']<n];low=[convert(b) for b in lower if b['end']<n]
  now=low[-1]['time']+305
  with patch.object(native,'rejection',record):native.sweep_observation(cfg,symbol,src,low,now)
  data,*_=r.detect(a);wanted=list(zip(np.flatnonzero(data['sweep_choch_retest']['entry_side']).tolist(),data['sweep_choch_retest']['entry_side'][data['sweep_choch_retest']['entry_side']!=0].tolist()))
  assert observed==wanted,(symbol,observed[:10],wanted[:10],len(observed),len(wanted))
  print(symbol,'PASS',flush=True)
print(json.dumps(dict(symbols=50,source_bars=checks,choch_events=events,structure_and_retest_parity=True)))
