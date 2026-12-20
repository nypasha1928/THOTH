"""Temporary public-candle batch spool; no trading/account state is stored here."""
import json,sqlite3,tempfile
from pathlib import Path

class CandlePackets:
    def __init__(self,directory):self.directory=Path(directory)
    def __enter__(self):
        self.directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(prefix='scan-',dir=self.directory)
        self.db=sqlite3.connect(str(Path(self.temp.name)/'packets.sqlite'))
        self.db.execute('CREATE TABLE packets(symbol TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        return self
    def __setitem__(self,symbol,value):
        payload={'error':str(value)} if isinstance(value,Exception) else {'rows':value}
        self.db.execute('INSERT OR REPLACE INTO packets VALUES(?,?)',(symbol,json.dumps(payload,allow_nan=False)))
    def __getitem__(self,symbol):
        row=self.db.execute('SELECT payload FROM packets WHERE symbol=?',(symbol,)).fetchone()
        if row is None:raise KeyError(symbol)
        value=json.loads(row[0])
        return RuntimeError(value['error']) if 'error' in value else value['rows']
    def __exit__(self,*args):
        try:self.db.close()
        finally:self.temp.cleanup()
