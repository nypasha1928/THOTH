"""Bounded blocking authentication work; never runs trading supervisors.

One web process remains required. Queue limits bound memory, while the separate
pools keep expensive password checks from consuming every session-check worker.
"""
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor


class AuthBusy(Exception):
    pass


class WorkPool:
    def __init__(self,workers,capacity,name):
        self.executor=ThreadPoolExecutor(max_workers=workers,thread_name_prefix=name)
        self.slots=threading.BoundedSemaphore(capacity)

    async def run(self,fn,*args):
        if not self.slots.acquire(blocking=False):raise AuthBusy()
        try:future=self.executor.submit(fn,*args)
        except BaseException:
            self.slots.release();raise
        # Release only when the actual work completes, not when a disconnected
        # caller stops awaiting queued or running password work.
        future.add_done_callback(lambda _:self.slots.release())
        wrapped=asyncio.wrap_future(future)
        # Do not let disconnects cancel queued futures and prematurely free their
        # admission slots while executor queue items still retain request data.
        wrapped.add_done_callback(lambda f:None if f.cancelled() else f.exception())
        return await asyncio.shield(wrapped)


LOGIN_WORK=WorkPool(4,1024,'thoth-login')
SESSION_WORK=WorkPool(8,1024,'thoth-session')
