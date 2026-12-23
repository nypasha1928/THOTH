"""Compare production admission rules to the frozen research masks, no orders."""
import importlib.util,sys
from datetime import datetime,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from thoth.models import Settings
from thoth.combined_ob_sma import HYBRID,schedule_block
path=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'docs/review/hybrid72/research_schedule.py'
spec=importlib.util.spec_from_file_location('research_schedule',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
cfg=Settings(strategy=HYBRID,symbols=['ETHUSDT','CAKEUSDT','ENAUSDT'])
checks=0
for month,day in [(7,6),(12,7)]:
 monday=datetime(2026,month,day,tzinfo=m.NY)
 for i in range(7*24*60):
  stamp=(monday+timedelta(minutes=i)).timestamp()
  assert (not schedule_block(stamp,cfg,'ETHUSDT'))==m.preferred(stamp,True)
  for s in ['CAKEUSDT','ENAUSDT']:assert schedule_block(stamp,cfg,s) is None
  checks+=3
print(f'PASS: {checks} minute/symbol checks; runtime equals research masks in winter/summer; no orders')
