# Order Block · 4h Close · Second Rejection · No Filters

Separate strategy ID: `ob_4h_second_rejection_close`. Existing strategy selections and live activation are unchanged. Select it explicitly under Settings and save while entries are paused. Switching strategy requires a flat, reconciled account; this change neither closes existing positions nor enables orders.

## Entry sequence

1. A native Order Block forms on a completed UTC-aligned 4h candle. Formation alone never enters. All valid positive-price zones qualify; there is no per-coin strength threshold.
2. A later candle touches the original demand/supply box: the first revisit. The original formation candle cannot count.
3. After that touch, a later completed 4h candle must be entirely clear above demand / below supply. Consecutive touching candles are one visit.
4. On the second separate return, the **first touching candle must close above demand high for Long, or below supply low for Short**. Equality/inside closes fail. A later candle in that visit cannot retry; third visits cannot enter.
5. A strict far-edge wick breach invalidates the zone. Zero-volume filler bars cannot create visits or separation. Equal boundary touches count. Conflicting Long/Short candidates on one close are skipped; same-side candidates choose the newest formation and then zone ID deterministically.

No SMA7/50, SMA200, RSI, volume-MA, directional strength or dedicated entry-hour block is applied. Normal account permissions, available slots, loss limits, per-coin cooldowns and general trading-window controls still apply. A valid signal is not a guaranteed fill. Entries require the latest completed 4h signal, and source geometry/quote are checked again before submission. Startup observations establish a baseline instead of replaying old signals. An unavailable quote or price already beyond the zone's far edge blocks submission.

Zones use frozen original boundaries, independently of the native indicator's later overlap resizing. Every unbroken tracked zone remains eligible; only the newest 23 per side are displayed. Warm-up determines which historical zones can be known. Chart reloads with shorter history can therefore show different references from durable execution state. Execution checkpoints preserve all tracked zones, visit counters, separation evidence and native formation state. Missing/revised history uses the existing backfill/checkpoint invalidation rules. No future pivot information is used.

## Holding and protections

This is an **entry-only** signal strategy. If this coin already has a managed position, new same-side and opposite signals are ignored. There is no opposite-signal exit or reversal. Hard stop and per-coin P&L trailing manage the tested exits; account/manual/scheduled exits remain active.

First-save tested preset (also available as an explicit draft-reset button):

| Setting | Value |
|---|---:|
| Position notional | $50 |
| Maximum concurrent positions | 10 |
| Hard stop | $0.50 gross |
| Per-coin P&L trailing activation | $2.50 |
| Fixed trailing drop | $0.10 |
| Combined P&L trailing | Off |
| Breakeven | Off |

Sizing, dollar stop and P&L trailing controls remain editable after that one-time preset; changing them departs from the test. Leverage, account protections and selected markets are retained. No candidate list is loaded automatically. SMA exits, price trailing, breakeven and take profit are disabled for this profile to preserve its tested protection-only behavior; combined account trailing can be configured independently. Dollar P&L thresholds are gross monitored values, not guaranteed net realized returns after fees/slippage. Server-sampled trailing can execute beyond its threshold.

On the 4h chart, `R2▲` / `R2▼` identify closed second-rejection references; `E`/`X` identify recorded fills. Other chart intervals are view-only and cannot trigger this strategy. History retains expandable zone, first-visit, separation and rejection evidence, also included in Copy all.

## Test basis and limitations

The selected unfiltered 4h second-closed-rejection research covered the common 26-day scoring interval October 15–November 10, 2026 (New York), across 50 crypto symbols after warm-up. At maximum 10 concurrent positions the simulated closed net was +$22.37 with $18.74 maximum mark-to-market drawdown; maximum 50 gave +$19.33 and $25.22 drawdown (actual peak 21). These are research results, not future return estimates. Increasing capacity did not improve this test. Higher-cost stress remained positive but reduced profit; the first chronological half was negative. Full account margin/funding/liquidation, lot/tick rules and production latency were not modeled in those figures.

The production state machine was checked against all 8,950 saved complete 4h bars across the 50 symbols: all 244 raw research signals and chosen original zones matched. The committed public ETH fixture independently preserves three research signals and zone identities. Unit/integration tests additionally cover separate visits, failed closes, conflicts, far-edge invalidation, checkpoint restore, freshness, final quote checks, metadata retention and synthetic trailing/stop behavior. Research datasets are not bundled into production.

This implementation is a separate reviewable addition, not an optimization claim or a deployment. Existing strategies keep their trading behavior.

## Implementation verification

- 850 unit/API/synthetic-execution tests passed.
- Full desktop/mobile Chromium smoke passed, including separate strategy selection, unchanged selected markets, locked 4h/hold behavior, explicit save, preset flags, editable stop/trailing persistence and unlocked controls when leaving this profile. No activation requests, JavaScript errors or overflow.
- JavaScript syntax checks and `git diff --check` passed.
- No production connection, deployment, credentials or real orders were used.
