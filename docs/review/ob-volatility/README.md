# Original THOTH: OB Strength 1h · 5m Volatility Filter

Repository: `nypasha1928/THOTH`. Testing branch: `codex/ob-volatility-testing`, based on `00137e0645a913dfeeb2ecefde5b1acb9efcb959` (the existing volatility/position-controls review). Customer THOTH remains a separate repository. No production host, credentials, running service, production volume or existing Compose file is changed by this branch.

## Strategy

New identity: `crypto_ob_strength_1h_volatility5m`. Uses the existing original All50 formed Order Block detector on CLOSED UTC1h candles, with the exact frozen raw-width thresholds. The [research context](context.json) pins all50 values, including the original zero minima for INJ/WLD. No SMA, daily direction, RSI or volume confirmation.

New-entry permission uses closed5m Wilder ATR14 as a percent of close compared with the median of the previous288 ATR% readings, excluding current. Low<=0.75x blocks; Normal/High permit (High>=1.50x). Missing, stale, gapped or incomplete evidence blocks entry. Read306 bars to retain305 completed observations when a forming candle is present. The forming candle never affects the gate. Completed proof is reused within its5m bucket; lower-timeframe reads occur only for a qualifying entry formation while its gates are enabled and its default schedule permits entry. Permission is checked before queuing and again in the submission guard; a new5m boundary invalidates old permission. No :07 delay.

Default60h New York/DST schedule: Wednesday/Thursday all day; Monday/Tuesday/Friday16 and21; Saturday/Sunday04,08,23. Both schedule and volatility gates restrict entry only. Opposite closed1h OB at >=entry minimum*32/33 closes only regardless of these gates; it never reverses the same signal. Stops and trailing remain active during entry pauses or blocked hours.

Defaults: $50 market notional, maximum10 positions, $1 gross dollar stop, per-coin P&L trailing$2 activation/$0.10 giveback; combined trailing, breakeven, fixed TP and price trailing off. Ordinary account safety defaults still apply. The model enforces normal validation and risk bounds (for example, stop below initial margin). Core1h/5m signal rules and tested widths stay fixed; supported risk values and either gate can be edited. Custom settings are not covered by the original replay result.

## Original dashboard

The new dropdown entry stages all50 default instruments plus the risk defaults. Selecting it again or pressing the existing agreed-preset action stages defaults again. Saving applies the editable draft; reload preserves saved edits. The existing per-position trailing editor, Close position/Close all, volatility dial and Fed panel remain available. No order activation occurs on selecting or saving the profile. A flat/reconciled account is still required to switch unrelated strategy identities.

## Evidence

- 892 retained original regression tests passed.
- 11 focused checks passed: frozen threshold provenance, presets/edits/fingerprint, permission/staleness,60h schedule/DST, detector checkpoint recovery, protected fake-exchange fill/recovery, Low/outside-hours opposite close-only exit, runner dispatch, forming-candle exclusion/full ATR window, final-submit5m expiry and proof-cache refresh at the next5m boundary.
- [Browser evidence](browser-checks.json): original dashboard, desktop1440/mobile390; defaults, dollar trailing mode, both gates, edited save/reload and default reselection. Live execution was disabled and public data replaced with explicit test fixtures.
- Cloud Linux Docker image built and passed health,50-symbol defaults, edited save and restart persistence with live disabled, no credentials and a separate data volume. [Evidence](docker-checks.json).
- Historical research net+$208.12/DD$16.20 at cap10 is previous backtest evidence, not a result of these software tests or a live profitability guarantee. Source records are in the separate private customer PR15 and the original research workspace. This implementation has not rerun or independently validated that profitability replay.

## Standalone local review

`compose.volatility-testing.yaml` is standalone. Do not combine it with production Compose files. It binds localhost8118 by default, creates its own volume and explicitly disables live execution and unverified live execution. It mounts no credentials and starts no reverse proxy. It is an original-dashboard settings/recovery preview, not a simulated exchange execution mode and not a Bybit testnet connection. Execution tests use a private fake exchange instead.

From a separate checkout of the exact reviewed testing commit:

```powershell
$env:THOTH_TEST_PORT='8118'
docker compose -p thoth-ob-volatility-testing -f .\compose.volatility-testing.yaml up --build -d --wait --wait-timeout 120
Invoke-RestMethod 'http://127.0.0.1:8118/healthz'
Start-Process 'http://127.0.0.1:8118/#settings'
```

Keep the original production and customer folders/volumes separate. A Windows host was unavailable for verification. The Cloud image build uses a temporary BuildKit CA secret for its managed network; normal Docker builds do not need that secret. TLS verification stays enabled, and the secret is not copied into the image.

The new saved strategy identity cannot be read by older builds. Do not point this test checkout at production data or restore test data into the production/customer volume. Existing customer Windows updater scripts do not apply to this original-repository testing branch. This branch is not merged or deployed to production.
