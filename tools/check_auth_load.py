"""Localhost-only login burst benchmark; test password and temporary storage.

Uses one real Uvicorn/auth worker, not a simulator of the trading application.
No external URL option exists intentionally. Not a production capacity rating.
"""
import asyncio,collections,hashlib,json,math,os,secrets,socket,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def summary(values):
    v=sorted(values)
    return {'p50_ms':round(v[max(0,math.ceil(.5*len(v))-1)],1),
            'p95_ms':round(v[max(0,math.ceil(.95*len(v))-1)],1),'max_ms':round(max(v),1)} if v else {}

async def main():
    report={'scope':'isolated auth-only; same source IP; initialized scrypt; no MFA, TLS, proxy, dashboard workload or trading',
            'workers':1,'host_cpu_count':os.cpu_count(),'rounds':[],
            'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('thoth/auth.py','thoth/auth_work.py','thoth/security.py')}}
    with tempfile.TemporaryDirectory(prefix='thoth-auth-benchmark-') as tmp:
        password=secrets.token_urlsafe(32)
        env=dict(os.environ,THOTH_PASSWORD=password,THOTH_DB=tmp+'/live.sqlite',THOTH_ENABLE_LIVE='0',THOTH_PUBLIC_HOST='',PYTHONPATH=str(ROOT))
        for name in tuple(env):
            if name.startswith('THOTH_BYBIT_') or name=='THOTH_PASSWORD_FILE':env.pop(name,None)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        process=subprocess.Popen([sys.executable,'-m','uvicorn','tools.auth_load_server:app','--host','127.0.0.1','--port',str(port),'--workers','1','--no-access-log'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=(log:=open(tmp+'/server.log','w')))
        if hasattr(os,'sched_getaffinity'):
            cpus=sorted(os.sched_getaffinity(process.pid))[:2];os.sched_setaffinity(process.pid,cpus)
            report['server_cpu_affinity_count']=len(cpus)
        url=f'http://127.0.0.1:{port}'
        try:
            async with httpx_client(url,2) as health:
                for _ in range(150):
                    try:
                        if (await health.get('/healthz')).status_code==200:break
                    except Exception:pass
                    await asyncio.sleep(.1)
                else:raise RuntimeError('Test auth server unavailable')
                async with httpx_client(url,1100) as client:
                    for n in tuple(int(x) for x in os.environ.get('THOTH_LOAD_LEVELS','10,100,250,500,1000').split(',')):
                        if not 1<=n<=1000:raise ValueError('Benchmark levels must be between 1 and 1000')
                        gate=asyncio.Event();done=asyncio.Event();samples=[];health_codes=[]
                        async def observe():
                            while not done.is_set():
                                started=time.perf_counter()
                                try:health_codes.append((await health.get('/healthz')).status_code)
                                except Exception:health_codes.append('error')
                                samples.append((time.perf_counter()-started)*1000)
                                await asyncio.sleep(.05)
                        async def login():
                            await gate.wait();started=time.perf_counter()
                            try:
                                response=await client.post('/api/login',json={'password':password})
                                return response.status_code,(time.perf_counter()-started)*1000,response.cookies.get('thoth_session')
                            except Exception as exc:return 'transport_error:'+type(exc).__name__,(time.perf_counter()-started)*1000,None
                        watch=asyncio.create_task(observe())
                        tasks=[asyncio.create_task(login()) for _ in range(n)]
                        started=time.perf_counter();gate.set();results=await asyncio.gather(*tasks)
                        elapsed=time.perf_counter()-started;done.set();await watch
                        # Verify every returned session, not a shared cookie-jar identity.
                        async def probe(token):
                            if not token:return False
                            try:return (await client.get('/api/load-probe',headers={'Cookie':'thoth_session='+token})).status_code==200
                            except Exception:return False
                        verified=await asyncio.gather(*[probe(token) for _,_,token in results])
                        row=dict(concurrent_logins=n,statuses=dict(collections.Counter(str(s) for s,_,_ in results)),
                                 elapsed_seconds=round(elapsed,3),successful_session_probes=sum(verified),
                                 login_latency=summary([t for _,t,_ in results]),health_latency=summary(samples),health_statuses=dict(collections.Counter(str(x) for x in health_codes)))
                        try:
                            row['server_peak_rss_kb']=next(int(line.split()[1]) for line in Path(f'/proc/{process.pid}/status').read_text().splitlines() if line.startswith('VmHWM:'))
                        except (OSError,StopIteration):pass
                        report['rounds'].append(row);print(json.dumps(row),flush=True)
                        (ROOT/'docs/review/login-concurrency/load-results.json').write_text(json.dumps(report,indent=2)+'\n')
                        if sum(verified)!=n:print('Incomplete burst; collecting remaining levels for diagnosis',flush=True)
            out=ROOT/'docs/review/login-concurrency/load-results.json';out.write_text(json.dumps(report,indent=2)+'\n')
            print('Completed bursts; see per-level successes in report:',out,flush=True)
        finally:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            log.close()
            errors=Path(tmp+'/server.log').read_text()
            if 'ERROR' in errors:print('Server diagnostics:',errors[-2500:],flush=True)

def httpx_client(url,count):
    import httpx
    return httpx.AsyncClient(base_url=url,trust_env=False,timeout=120,limits=httpx.Limits(max_connections=count,max_keepalive_connections=0))

if __name__=='__main__':asyncio.run(main())
