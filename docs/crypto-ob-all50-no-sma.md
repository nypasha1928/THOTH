# Crypto OB · 1h Close · All 50 Strength · No SMA · $2 Preset

Separate strategy: `crypto_ob_strength_1h_all50_closeonly`. Select this option for the tested broader universe. The original `crypto_ob_strength_1h_close` still supports its original15 coins and reversal rules; selecting a larger market list never redefines a strategy's strength catalogue.

## Exact rules

- CLOSED UTC-aligned1h formed Order Blocks only, at the fixed raw high-minus-low threshold for each of the50 research symbols. No breaks, S/R, RSI, SMA200, Daily confirmation, SMA7/50, volume-MA or dedicated entry-hour filter. Generic account trading schedules and risk limits still apply when configured.
- A flat coin can enter only on a latest completed strength-qualified formation. Same-direction holdings do not add exposure. Old first-observation signals, missed slots and capacity-blocked entries are not replayed.
- An opposite completed1h formation at entry minimum ×32/33 closes the position only, independently of trend. It does not immediately open the reverse side. These are **formation entries**, not the newer4h retest/rejection sequence.
- All50 original research thresholds are retained. INJUSDT and WLDUSDT have0 entry minimum: positive-width native formations can enter, exactly as in this test. This is deliberately separate from the existing positive-strength48 / SMA200 / Daily profiles where zero-minimum entries remain excluded. Zero does not invent strength for an unknown coin. Unsupported symbols require an explicit threshold definition; no such value is silently guessed.
- Native state uses one raw unfiltered detector and derives independent entry/exit eligibility; durable identity includes symbol/timeframe/minima/strategy. Gaps, stale source evidence and wrong-symbol/strategy evidence fail closed.

## Editable defaults

First explicit save (or the explicit draft-preset button) applies:

| Setting | Default |
|---|---:|
| Position notional | $50 |
| Maximum concurrent positions | 10 |
| Individual gross hard stop | $0.50 |
| Per-coin P&L trailing | On |
| Trailing activation / fixed-dollar drop | $2 / $0.10 |
| Combined P&L trailing | Off |
| Breakeven / price trailing / take profit | Off |

Position size, dollar stop, maximum positions, per-coin/combined P&L trailing and optional protective settings remain editable. Later saves preserve edits; a later strategy re-selection does not automatically reset a previously applied preset. The preset button changes the draft only until Save. These are shared saved account settings, not separate per-strategy settings wallets. SMA entry/exit toggles remain off because this strategy has no SMA rules. Changing a valid protection/size setting departs from the tested result; invalid values or unsupported symbols still need a readable validation error.

Leverage and account protection percentages remain yours. Selection loads the separate saved **Crypto · All50 OB Strength Candidates** draft list (or its previously edited subset). The market list can be changed to another supported subset of these50; the label does not force50 simultaneous positions. Nothing is saved/activated just by selecting or loading a list.

Pause entries before editing. This is a different strategy from the original15 or other profiles; switching requires a flat/reconciled account and settled pending orders. Saving cannot close positions to force a switch. Existing positions retain their entry-time hard stops/price-trailing settings; account P&L trailing changes use the existing monitored-cycle reset semantics. Stops, opposite exits and trailing management continue during entry pauses. No automatic live activation or production deployment is part of this addition.

## Visible settings and diagnostics

The settings table lists all50 entry minima and exact32/33 exit minima (display may be rounded; the exact value is available in its tooltip). Saved history includes the frozen original strength evidence and source labels. The1h chart shows strength-qualified formation references; other chart timeframes are display-only. The readiness description states no SMA/Daily/extra hour block and close-only opposite exits.

The former giant validation dump is replaced in the browser by readable error messages without echoing the submitted settings object. Strength profiles also precheck unsupported selections and name the coins and compatible strategy/list. The server remains authoritative; connectivity/catalogue errors do not silently alter coins or invent defaults. Original profiles' rules and fixed protection restrictions are retained.

## Research provenance

Same all50 no-confirmation test: October13,2026 05:00EDT to November10,2026 04:00EST, exclusive,28 days. $50 notional, $0.50 stop, $2/$0.10 per-coin trailing, combined/BE off, relaxed opposite close-only exit. Cap10 closed net+$73.11, estimated marked drawdown$31.88. Cap50 closed net+$155.61, drawdown$73.84. These are historical research figures, not future return estimates or a guarantee for a small live account.

Fees5.5bps and adverse slippage2bps per side included; funding, liquidation, margin/cash constraints, lot/tick limits, exchange latency and live account protection pauses were not. Trailing used minute-close samples and next tradable-minute opens, stops used minute extremes and gaps. Thresholds and the trigger were chosen using repeatedly inspected historical data. Live sampling/fees/slippage can exceed dollar actions.

Native replay checked all36,000 completed hourly bars across50 symbols: all2,205 raw entry formations and2,326 relaxed exit formations matched the saved research eligibility exactly. Synthetic tests verify editable defaults, zero-minimum semantics, checkpoint parity, warmup without200hours, stale submission guards, paused-entry opposite exits, no reversal, trailing settlement and protected-position switch rejection. No real exchange connection is used for validation.

Verification completed: 870 unit/API/synthetic-execution tests passed. Full desktop/mobile Chromium smoke passed, including all50 selection, strength table, editable stop/size/count/trailing, preserved values on reselection, draft-only preset reset, unsupported-original-list preflight and readable422 messages without echoing the input object. No JS errors/overflow or activation requests. Python/JS syntax and diff checks passed. Generated baseline screenshots were restored.

The strategy label includes **3% Lower Exit** for clarity. This is a rounded display label for the unchanged exact32/33 exit threshold; no entry, exit or protection calculation changed.
