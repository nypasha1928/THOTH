import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from thoth.lab_cache import PublicCache

class PublicCacheTests(unittest.TestCase):
    def test_expired_data_is_replaced_and_failure_does_not_serve_stale(self):
        now=[0.];cache=PublicCache(64,32000,5,weight=len,clock=lambda:now[0])
        self.assertEqual(cache.get('coin',lambda:(1,)),(1,))
        now[0]=6
        def fail():raise OSError('fixture feed unavailable')
        with self.assertRaises(OSError):cache.get('coin',fail)
        self.assertEqual(cache.info()['units'],0)
        self.assertEqual(cache.get('coin',lambda:(2,)),(2,))
        self.assertEqual(cache.info()['entries'],1)

    def test_mixed_pages_and_symbols_respect_total_bar_and_entry_bounds(self):
        cache=PublicCache(64,32000,5,weight=len)
        for i in range(500):cache.get(i,lambda:tuple(range(1000)))
        self.assertEqual(cache.info()['units'],32000)
        self.assertEqual(cache.info()['entries'],32)
        small=PublicCache(64,32000,5,weight=len)
        for i in range(500):small.get(i,lambda:(1,))
        self.assertEqual(small.info()['entries'],64)

    def test_concurrent_same_key_refresh_uses_one_request(self):
        cache=PublicCache(64,32000,5,weight=len);started=Event();release=Event();calls=[]
        def load():
            calls.append(1);started.set();release.wait(5);return (123,)
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures=[pool.submit(cache.get,'coin',load) for _ in range(8)]
            self.assertTrue(started.wait(5));release.set()
            self.assertEqual([f.result(5) for f in futures],[(123,)]*8)
        self.assertEqual(len(calls),1)

    def test_different_keys_can_fetch_concurrently(self):
        cache=PublicCache(64,32000,5,weight=len);first=Event();second=Event()
        def a():first.set();assert second.wait(5);return (1,)
        def b():second.set();assert first.wait(5);return (2,)
        with ThreadPoolExecutor(max_workers=2) as pool:
            one=pool.submit(cache.get,'a',a);two=pool.submit(cache.get,'b',b)
            self.assertEqual(one.result(5),(1,));self.assertEqual(two.result(5),(2,))
