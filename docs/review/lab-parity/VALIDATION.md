# Lab parity validation

- 1029 native/Lab regression tests passed (271.208 seconds). Includes clean-process real-transport blocking, credentials/path isolation, mixed-profile API edits, simulated ATR stop updates, cold restart recovery and retained source ownership.
- Local HTTPS browser checks passed with generated public-data fixtures and mocked Fed/push responses: secure login cookie, visible250USDT initial simulated balance,34 grouped profiles, mixed72h/CAKE-ENA preset edits, saved coin subset, optionalATR,15m chart,8page colors,1440/390/320px layouts, start/pause without acknowledgment, save/reload and state persistence across server restart. Restart deliberately requires signing in again; same password and saved state remain valid.
- Four separate prepare/setup tests were skipped by their existing root-only guard in this non-root environment. The prepare script is byte-identical to the already-deployed Lab base; real server secret ownership and mounts still require operator verification during deployment.
- Cache/packet allocation fixture:293symbols,1000bars each,3cycles. Previous allocation peak 219.0MiB; bounded fixture 31.5MiB. This isolates allocation behavior; it is not total production app memory or a capacity guarantee.
- Compose, Dockerfile, simulated order transport, public market adapter, cache/packet bounds and prepare script are byte-identical to Lab base d1ae7d5; SHA256 evidence retained.
- Python compilation, JavaScript syntax and git whitespace checks passed.

Source parity target is deployed THOTH commit784eb4d6b355ad188fb77c676ccac142e65f994f. Lab-only adjustment retains the THOTH Lab browser title after route changes. No production service, DNS, Caddy route, credentials or user volume was changed during preparation. Real orders and payments remain disabled in Lab. Actual public data availability and real phone delivery were not exercised in these mocked browser fixtures.
