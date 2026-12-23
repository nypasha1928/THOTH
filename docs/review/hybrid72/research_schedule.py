"""Original60 plus Tuesday/Friday16:00–24:00 New York."""
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
NY=ZoneInfo('America/New_York')
def preferred(timestamp,proposed=False):
 d=datetime.fromtimestamp(timestamp,NY);w=d.weekday();h=d.hour
 if proposed:return preferred(timestamp,False) or (w in (1,4) and h>=16)
 return w in (2,3) or (w in (0,1,4) and h in (16,21)) or (w in (5,6) and h in (4,8,23))
def mask(start,n,proposed=False):return np.array([preferred(start+i*60,proposed) for i in range(n)],dtype=bool)
