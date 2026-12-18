import _environment
import asyncio
import base64
import tempfile
import threading
from types import SimpleNamespace
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import httpx
from fastapi import FastAPI,Request
from thoth import auth
from thoth.auth_work import WorkPool,AuthBusy
from thoth.security import SecurityStore,password_hash,password_matches,totp

PASSWORD='concurrency-fixture-password'


class ConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=SecurityStore(self.temp.name)
        with self.store.edit() as (state,db):state['password']=password_hash(PASSWORD)
        self.patches=[patch.object(auth,'_store',self.store),patch.object(auth,'PASSWORD',PASSWORD)]
        for p in self.patches:p.start()
        auth._attempts.clear()
        app=FastAPI()
        @app.middleware('http')
        async def guard(request:Request,call_next):
            response=await auth.guard(request)
            return response if response is not None else await call_next(request)
        @app.get('/healthz')
        async def health():return {'ok':True}
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver')

    async def asyncTearDown(self):
        await self.client.aclose()
        for p in reversed(self.patches):p.stop()
        auth._attempts.clear();self.temp.cleanup()

    async def test_shared_ip_valid_burst_and_failure_limit(self):
        results=await asyncio.gather(*[self.client.post('/api/login',json={'password':PASSWORD}) for _ in range(25)])
        self.assertTrue(all(r.status_code==200 for r in results))
        # Failures persist even when another person at the same NAT logs in.
        self.assertEqual((await self.client.post('/api/login',json={'password':'wrong'})).status_code,401)
        self.assertEqual((await self.client.post('/api/login',json={'password':PASSWORD})).status_code,200)
        for _ in range(4):self.assertEqual((await self.client.post('/api/login',json={'password':'wrong'})).status_code,401)
        self.assertEqual((await self.client.post('/api/login',json={'password':'wrong'})).status_code,429)

    async def test_health_request_progresses_during_password_check(self):
        entered=threading.Event();release=threading.Event()
        def blocked(*args):
            entered.set();release.wait(5);return password_matches(*args)
        with patch('thoth.security.password_matches',side_effect=blocked):
            pending=asyncio.create_task(self.client.post('/api/login',json={'password':PASSWORD}))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait,2))
                result=await asyncio.wait_for(self.client.get('/healthz'),.5)
                self.assertEqual(result.status_code,200)
            finally:release.set();await pending

    async def test_bounded_pool_keeps_slot_until_cancelled_work_finishes(self):
        pool=WorkPool(1,1,'test-auth-bound')
        entered=threading.Event();release=threading.Event()
        def blocked():entered.set();release.wait(5)
        task=asyncio.create_task(pool.run(blocked))
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait,2))
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):await task
            with self.assertRaises(AuthBusy):await pool.run(lambda:None)
            release.set()
            await asyncio.to_thread(pool.executor.shutdown,wait=True)
        finally:release.set();pool.executor.shutdown(wait=True)

    async def test_cancelled_queued_work_retains_admission_slot(self):
        pool=WorkPool(1,2,'test-auth-queued')
        entered=threading.Event();release=threading.Event()
        def blocked():entered.set();release.wait(5)
        first=asyncio.create_task(pool.run(blocked))
        self.assertTrue(await asyncio.to_thread(entered.wait,2))
        queued=asyncio.create_task(pool.run(lambda:None))
        await asyncio.sleep(.01)
        try:
            queued.cancel()
            with self.assertRaises(asyncio.CancelledError):await queued
            with self.assertRaises(AuthBusy):await pool.run(lambda:None)
        finally:
            release.set();await first
            await asyncio.to_thread(pool.executor.shutdown,wait=True)

    async def test_forged_session_rejected_without_database_read(self):
        cookie=auth.token(revision=0)
        forged=cookie.rsplit('.',1)[0]+'.'+('0'*64)
        with patch.object(self.store,'read',side_effect=AssertionError('Database must not be used')):
            self.assertFalse(auth.authorized(SimpleNamespace(cookies={'thoth_session':forged})))

    async def test_body_limit_is_enforced_before_password_work(self):
        with patch.object(self.store,'login') as login:
            result=await self.client.post('/api/login',content=b'x'*65537)
            self.assertEqual(result.status_code,413);login.assert_not_called()

    async def test_reset_during_password_check_cannot_issue_new_revision(self):
        def changed(*args):
            with self.store.edit() as (state,db):state['revision']+=1
            return True
        with patch('thoth.security.password_matches',side_effect=changed):
            with self.assertRaises(ValueError):self.store.login(PASSWORD,'',PASSWORD)

    async def test_concurrent_totp_is_consumed_once(self):
        now=1792454400.;self.store.clock=lambda:now
        secret=base64.b32encode(b'concurrency-test-secret').decode()
        with self.store.edit() as (state,db):
            state['totp_secret']=self.store.cipher().encrypt(secret.encode()).decode()
        code=totp(secret,int(now//30))
        def login():
            try:self.store.login(PASSWORD,code,PASSWORD);return True
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:login(),range(2)))
        self.assertEqual(sorted(results),[False,True])
