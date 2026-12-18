"""Isolated real auth middleware; never import app or a trading supervisor."""
from fastapi import FastAPI,Request
from thoth.auth import guard,security_store,PASSWORD
from thoth.security import password_hash
with security_store().edit() as (state,db):state['password']=password_hash(PASSWORD)
app=FastAPI()
@app.middleware('http')
async def authentication(request:Request,call_next):
    response=await guard(request)
    return response if response is not None else await call_next(request)
@app.get('/api/load-probe')
async def probe():return {'ok':True}
@app.get('/healthz')
async def health():return {'ok':True}
