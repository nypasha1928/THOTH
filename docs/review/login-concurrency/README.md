# Bounded login concurrency and shared-IP bursts

## Scope and implementation

Original `nypasha1928/THOTH`, based on `cd2bd1e` (trailing meter fix on top of retained strategy management). No customer repository, trading rules, order handling, deployment configuration or production data were changed.

- Move authentication/session database and crypto work off the ASGI event loop. Login work has four threads and at most 1,024 queued/running jobs; other guard work has a separate eight-thread pool and the same admission bound. Overload returns HTTP 503 with `Retry-After: 2`.
- Keep an admission slot until the queued/running work actually finishes, even if its caller disconnects. Avoid uncapped executor backlog from cancelled queued requests.
- Verify the expensive scrypt password against a read snapshot before acquiring the SQLite write transaction. Recheck password, user identity and security revision under the write lock before consuming MFA or issuing a session. A concurrent reset cannot authorize the new credential generation with an old password.
- Count failed password/MFA logins instead of all in-progress login attempts against the IP failure bucket. Successful logins do not erase other recent failures. After five recorded failures, later requests are throttled for the existing 15-minute window; already-running checks can still finish. This does not promise exemption for valid users behind an IP with recent failures.
- Preserve single-use authenticator and recovery behavior. Expire inactive limiter buckets, lock access to revocation state, and reject forged/expired/oversized cookies before reading SQLite.
- Disable duplicate password-form submissions while waiting and display “Signing in…”. No automatic POST retries or password caching were introduced. Scrypt cost, cookie protections and security revision checks remain.

## Evidence

- Full repository regression run: **911 tests passed** at the initial implementation revision.
- Final focused authentication run: **11 tests passed**, including both original auth checks and eight concurrency/security checks. The final additions cover forged-cookie fast rejection and cancellation of queued work.
- Existing security suite: **12 tests passed**, including passkeys, TOTP/recovery reuse, concurrent revocation, password changes and private backup/restore.
- JavaScript syntax and Git whitespace checks passed.
- `stepped-load-results.json`: fresh-connection same-IP bursts of 10, 100, 250, 500 and 1,000 all completed successfully; every returned session passed its own authenticated probe.
- `confirmation-load-results.json`: another successful 1,000-login burst before final cancellation hardening.
- `load-results.json`: final confirmation, with hashes of the tested authentication source files. Consult it for the final latency, health and memory metrics.

## Reproduction and interpretation

Run `python tools/check_auth_load.py` with the project environment and `httpx` installed. It can only target its own localhost server. `THOTH_LOAD_LEVELS=1000` selects a single confirmation burst (maximum supported level 1,000).

The server is one Uvicorn process running the real auth middleware in a minimal FastAPI wrapper, with a temporary security DB, generated test password, initialized scrypt and live execution disabled. No trading supervisor is imported, no exchange calls occur, and no production credentials/data are copied. The child server is stopped and temporary security data removed afterward.

The Linux test server is pinned to two available CPU cores. This is **CPU affinity, not a production-equivalent VM or CPU quota**; client and server share a cloud host. TLS, reverse proxy, browser assets, real dashboard polling, MFA in the load burst, market workers and exchange traffic are excluded. There is no 2-GB memory limit. RSS reported is the server process, not all test-host memory.

Initial diagnostic runs reused idle HTTP connections and encountered transport errors while progressing between burst levels. The published acceptance runs use fresh connections for each request and no automatic retries, representing new client login bursts. Keepalive behavior and sustained dashboard traffic still require representative staging tests; these results must not be presented as complete production capacity.

## Operating limits and remaining work

A burst of 1,000 accepted logins is **queued service**, not instantaneous authentication. Two prior runs put p95 around 25 seconds; the final source-matched result is in `load-results.json`. This does not meet a hypothetical sub-five-second target for 1,000 logins, and no such production latency target has been established. Increasing web workers is not the solution for this application.

The Docker command remains one application worker. Session signing/revocation and limiter state remain process-local, and the trading supervisor is in the application process. Do not start multiple Uvicorn workers/replicas against one live account. Horizontally scaled authentication needs shared session/enforcement design and a separately owned trading engine first; this patch does not implement that architecture.

This is still a shared dashboard identity, not 1,000 isolated customer accounts or trading portfolios. Production acceptance requires matching staging hardware/proxy/TLS and realistic live-disabled workload, sustained and keepalive tests, resource/management-loop measurements, and independent customer identity/isolation work.

## Review and rollout

No deployment, merge or production-server stress test was performed. Preserve existing Compose files, volume and secret mounts. A future operator deployment should use the established paused-entry, verified-backup and recovery-check procedure. The branch includes the previously reviewed trailing-meter fix; keep the retained-position management implementation. Session cookies still invalidate on process restart as before.
