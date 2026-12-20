"""293-symbol packet/cache allocation comparison; fixture public data only."""
import json,resource,subprocess,sys,tempfile
from pathlib import Path
from contextlib import nullcontext
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if len(sys.argv)==1:
    print(json.dumps({mode:json.loads(subprocess.check_output([sys.executable,__file__,mode])) for mode in ('previous','bounded')},indent=2));sys.exit()
from functools import lru_cache
from thoth.lab_cache import PublicCache
from thoth.lab_packets import CandlePackets
now=[0.];cache=PublicCache(64,32000,5,weight=len,clock=lambda:now[0])
def page():
    return tuple(dict(time=1790000000+i*60,open=100+i*.1,high=101+i*.1,low=99+i*.1,close=100.5+i*.1,volume=1000+i*.1) for i in range(1000))
@lru_cache(maxsize=256)
def previous(symbol,bucket):return page()
with tempfile.TemporaryDirectory() as root:
    for wave in range(3):
        now[0]=wave*6.
        with (nullcontext({}) if sys.argv[1]=='previous' else CandlePackets(root)) as packets:
            for symbol in range(293):
                value=previous(symbol,wave) if sys.argv[1]=='previous' else cache.get(symbol,page)
                packets[str(symbol)]=[dict(row) for row in value]
            for symbol in range(293):
                value=packets[str(symbol)]
                assert len(value)==1000
print(json.dumps(dict(mode=sys.argv[1],cycles=3,symbols=293,bars_per_symbol=1000,peak_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2))))
