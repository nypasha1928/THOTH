# Original THOTH volatility preview

Base: `nypasha1928/THOTH` at `b16dafb48cd9716b5df0794723b6d4c9ab370ab7`.
Reference: `nypasha1928/THOTH-customer` at `d8581c399fbec9c313ea59d2490f78e6f4127b24`.
Branch: `codex/volatility-preview`.

## Behavior

Chart has a light-green instrument-style dial with a needle and a Fed panel. The same dial is used for every volatility reading. Only the dial and a small arrow are shown by default. Click the dial/arrow or press Enter to reveal the volatility analysis, ATR and update details; expanded details stay open during account refresh. Positions has the same dial immediately after Side, preserving the existing row-to-chart action and other position fields. Clicking the dial does not open the chart. Expanding a reading shows ATR14%, its five-minute timeframe, the classification rules and the New York update time. The needle is a low/normal/high category, not a directional prediction or probability. Unknown or stale readings have no active needle.

The calculation and Fed parser/persistent cache are ported from the pinned customer reference. Only completed five-minute public Bybit candles count. Wilder ATR14 as a percentage of close is compared with the median preceding-day readings: Low <=0.75x; High >=1.5x; otherwise Normal. Insufficient, gapped, invalid or stale data is unavailable. The separate display cache is bounded and does not use or alter execution candle checkpoints.

Fed data comes from the official FOMC calendar and verified target-range statement. Scheduled meetings use expected 2 p.m. America/New_York decision times (DST aware). The panel allows a browser-local UTC time override and displays range, price change and realized movement for pre60, post15 and post60 windows. Expected release time is not a guarantee of actual publication. Missing data is labelled, with no synthetic fallback. The last good public schedule and verified statements survive restart in `data/public-fed-calendar.json` (or beside the configured THOTH_DB). Failed refreshes preserve the last good cache and expose stale status. Calendar updates run as a separate public-data task; the API does not wait on a remote Fed fetch.

Signal alerts page has three independent, **off-by-default** browser-local opt-ins:

- High volatility on two completed five-minute readings for a currently managed position with a fresh monitoring snapshot.
- Fed reminder within 30 minutes before release.
- First-15-minute market recap within one hour after release, only when that complete window is available.

Preferences, bounded alert history and notification deduplication persist in this browser under `thoth.volatility.v1`, separate from trading configuration. Position high episodes deduplicate across reloads and reset after a low/normal reading. These are in-app notices while THOTH is open, not phone push or background notifications.

## Requested page arrangement

Account totals (LIVE USDT equity, open LIVE P&L, daily loss limit) now follow the readiness/status area. Daily Protection immediately follows those totals. The saved trading-symbols summary and its edit control are on Settings only, alongside the original settings and selection controls. Existing DOM nodes and event handlers are moved, preserving saved selections and risk controls; no trading settings are written by this arrangement.

## Display-only boundary

The volatility subsystem does not change strategies, orders, stops, sizing or trading settings. The later [position-control update](../position-controls/README.md) separately adds reviewed position actions and changes dollar-trailing defaults to apply to new positions only. The new API endpoints are GET-only and inherit the original authentication/security middleware. No order or settings mutation API is called by the new JavaScript. Chart symbol and manual release selection are view choices. All trading enablement remains governed by the original server flag, credentials, activation and protections. No production server connection, deployment or restart was performed.

## Verification

- **880 Python tests passed**, including ten new volatility/Fed/API tests. Live execution was disabled and exchange credential variables removed in the existing isolated test harness. Temporary databases were used.
- Checks cover forming-candle exclusion, high/low/stale/gapped inputs, closed event windows, New York DST, statement verification, persisted/corrupt/offline Fed cache, and unchanged live settings, positions, history and activation across display requests.
- Headless Chromium acceptance checks at desktop 1440px and mobile 390px/320px cover all three needle positions, click/keyboard details, expanded-state retention through account refresh, the positions column, Settings-only saved symbols, readiness/totals/Daily Protection order, Fed windows, three off-by-default alert settings, notification deduplication across reload, persisted settings, unavailable-data presentation, no page overflow, no browser mutation requests and unchanged disabled server execution state.
- JavaScript syntax checked with Node. Screenshots below use **controlled public-data responses and a browser-only fixture position**, not live account/order evidence. The original interface retains its LIVE labels; execution was disabled. External Fed/Bybit reachability and Windows/iOS browsers are not certified by these fixture checks.

Reproduce in an isolated checkout with dependencies installed:

```bash
.venv/bin/python -m unittest discover -s tests -q
node --check web/app.js
node --check web/volatility.js
.venv/bin/python tools/check_volatility_browser.py
```

Browser check requires Playwright and `/usr/bin/chromium`. It binds an ephemeral local port, uses a disposable database and explicitly disables live execution. Some sandbox environments require allowing local event-loop networking to run TestClient/Chromium.

[Overview and card order](desktop-overview.png) · [Chart dial](desktop-chart.png) · [Positions](desktop-positions.png) · [Alerts](desktop-alerts.png) · [Mobile 390](mobile-chart-390.png) · [Mobile 320](mobile-chart-320.png)
