# Lab update matching original THOTH

Target: `https://lab.thothtrade.com`, original `nypasha1928/THOTH` repository. This branch merges the deployed original THOTH review `784eb4d6b355ad188fb77c676ccac142e65f994f` into Lab memory-fix base `d1ae7d5f4c9c09275009cbb6bcce5ab6f39a6bb9`.

## Included

- Combined Strategies, including editable SMA trend and sweep/CHoCH profiles and 15m setup/chart support.
- OB1h + SMA50/20030m mixed profile: 72 New York entry hours for the saved watchlist; selected CAKEUSDT/ENAUSDT all-week exceptions. Shared default maximum10 positions, $50 notional each, $0.50 initial stop, fixed $1 trigger/$0.10 giveback; editable risk, selected coins and all-week exception list.
- Optional ATR Dynamic Action with completed candle inputs, retained stop ratchets, journal persistence, scoped position editing and trailing meters. Existing positions retain original protections and source-owned exits when switching strategies.
- Six organized strategy groups, 34 standard choices, current-only legacy compatibility, eight slate-blue/charcoal page palettes, clear navigation feedback, keyboard/reduced-motion support and responsive layout down to320px.
- Atomic settings/coin saves and dimmed saved buttons.

## Lab remains separate

Lab keeps original public feeds, local simulated orders, its existing balance/settings/positions/history, button-only start without account acknowledgment, Fed calendar and opt-in phone push. No live trading keys or live account data are imported. Simulation still omits live-exchange fees, funding, latency/depth, slippage and liquidation.

Lab Compose, Dockerfile/entrypoint, public-feed adapter, simulator, cache bounds/packet spooling, resource limits, volume name, password path, network and private upstream port are unchanged. Only the Lab application is restarted. Original Live and customer Review are not restarted, and Caddy/DNS are not edited.

A container restart pauses new entries; the existing Lab password remains valid, but sign-in is required again. Simulated stop execution/mark processing pauses while the Lab container is stopped; it is not exchange-held protection. Reconcile simulated positions before resuming entries.

## Operator update sequence

Use one reviewed command at a time; this is a sequence, not a bulk script.

1. Check `/opt/thoth-lab` status and current commit; fetch `codex/lab-thoth-parity` and verify the exact reviewed SHA.
2. Record current Lab image for rollback; check out only the Lab worktree at the reviewed commit. Preserve original `/opt/thoth` and its modified Caddyfile.
3. Run `python3 /opt/thoth-lab/tools/prepare_lab.py --host lab.thothtrade.com`. It reuses the existing dedicated password and updates `.lab.env` to the reviewed image tag. Validate the existing Lab Compose file and build only its `lab` service.
4. Check the image in an isolated test process with real execution disabled. Pause Lab entries, record simulated position status and stop only `thoth-lab-lab-1`.
5. Back up the stopped `thoth-lab_lab-paper` volume and verify the archive. Never use original THOTH or customer Review volumes.
6. Start `lab` with the established project/env-file/Compose paths and `--no-deps --no-build`. Verify health, exact image, dedicated mounts, limits, saved state and simulated-only execution before resuming Lab entries.

Review evidence is in `docs/review/lab-parity`. Local browser tests use generated public-data fixtures and mocked Fed/push responses; they are not proof of actual phone delivery or Bybit uptime. Heavy load tests require separate capacity planning.
