"""Deterministic cache-only RSS comparison, with no network or account access."""
import json,resource,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if len(sys.argv)==1:
    results={name:json.loads(subprocess.check_output([sys.executable,__file__,name])) for name in ('previous','bounded')}
    print(json.dumps(results,indent=2));sys.exit()
from functools import lru_cache
from thoth.lab_cache import PublicCache
now=[0.]
cache=PublicCache(64,32000,5,weight=len,clock=lambda:now[0])
def page():
    return tuple(dict(time=1790000000+i*60,open=100+i*.1,high=101+i*.1,low=99+i*.1,close=100.5+i*.1,volume=1000+i*.1) for i in range(1000))
@lru_cache(maxsize=256)
def previous(symbol,bucket):return page()
for wave in range(8):
    now[0]=wave*6.
    for symbol in range(50):
        if sys.argv[1]=='previous':previous(symbol,wave)
        else:cache.get(symbol,page)
print(json.dumps(dict(mode=sys.argv[1],requests=400,bars_per_request=1000,peak_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),retained_bars=previous.cache_info().currsize*1000 if sys.argv[1]=='previous' else cache.info()['units'])))
