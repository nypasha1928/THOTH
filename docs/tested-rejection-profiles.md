# Separate tested rejection presets

Two new selectable profiles preserve the previous OB profile and its $2.50 preset:

| Selection | Strategy ID | Per-coin activation / fixed drop |
|---|---|---|
| Order Block · 4h Close · Second Rejection · $1.75 Preset | `ob_4h_second_rejection_trailing175` | $1.75 / $0.10 |
| Price / SMA50 · 4h Close · First Rejection · $2 Preset | `sma50_4h_first_rejection_close` | $2 / $0.10 |

Both new profiles default on first explicit save to $50 position **notional**, maximum10 concurrent positions, $0.50 gross hard stop, per-coin P&L trailing ON, and breakeven/combined trailing OFF. Leverage, selected markets and account protection allowances are preserved. No coin list is auto-loaded. Choosing a profile edits the draft only; save feedback confirms persistence. The preset-reset button also changes the draft only. Sizing, dollar stop and P&L trailing stay editable after the one-time preset. The name indicates a preset, not a guarantee that later edited values equal it.

The prior `ob_4h_second_rejection_close` selection, its $2.50 activation, one-time flag and existing saved settings remain unchanged. New profiles use distinct IDs, preset flags, execution identities and checkpoints. Nothing chooses a profile, saves settings or enables orders automatically. Pause entries before editing. Switching into either profile requires a flat/reconciled account, as other unrelated strategy switches do; save does not close existing positions to make that switch possible.

## Entry rules

**OB $1.75:** identical entry signals to the prior unfiltered second-rejection OB strategy. A CLOSED4h native formation establishes frozen original boundaries; formation bar never enters. First separate visit touches the zone. A later wholly clear completed candle above demand/below supply separates the second visit. The first touching candle of the second visit must close beyond the proximal zone edge on the correct side, without a far-edge wick breach. Inside/equal closes fail, no later retry in that visit. Third visits do not enter. Conflicting directions skip; newest same-side original zone wins. No strength, SMA7/50, SMA200, RSI, volume-MA or extra entry-hour filter.

**SMA50 $2:** arithmetic SMA50 of the last50 completed4h closes **including the deciding close**. Long approaches from above, touches finalized SMA50 and closes above; Short approaches from below, touches and closes below. Prior closing price must be on that same SMA side; crossing/equality candles cannot enter. At least one wholly clear completed candle on that side arms the first return. Consecutive touching candles count as one visit. Only the first visit can enter; later returns are ignored until a change/equality of closing side resets the cycle. Zero-volume filler bars contribute calendar closes to SMA but cannot arm/touch/reset. No OB, SMA7/50 or SMA200 permission, RSI, volume-MA or hour filter. Historical higher-timeframe averages are never taken from forming/future candles.

Both generate signals only after a UTC-aligned4h close. At least51 completed input candles are needed for SMA50's previous/current-window proof. Entries use the latest completed4h signal; missed/held/capacity-blocked signals are consumed, not replayed. Startup observation establishes a baseline. Checkpoints preserve the full causal state across ordinary scans/restarts, and source/history changes trigger existing invalidation/backfill. Candle gaps block entries.

## Holding and evidence

These are entry-only profiles. If a coin already has a position, **same-side and opposite entry signals are ignored**. There is no signal exit, reversal, SMA exit or lower-strength opposite-OB exit. Hard stop and per-coin P&L trailing manage the tested exits; manual, daily/account loss and general scheduled controls remain active. Those controls may prevent entries or close positions independently. SMA/price-trailing/BE/take-profit exits are disabled to preserve the tested profile; account combined P&L trailing is separately editable after its initial OFF preset.

At submission, freshness, symbol, side and signal proof are rechecked with a fresh positive finite quote. OB also rejects quotes beyond the original far edge. SMA50 has no extra quote-versus-SMA direction filter; adding one would differ from the test. Unavailable quote blocks submission. SMA proof retains51 consecutive closes, prior/current SMA, the rejection OHLC and clear-candle/SMA-window proof. Actual exchange sizing, ticks and account checks still apply.

4h chart references are `R2` for OB and `P1` for SMA50; `E`/`X` mark actual recorded fills. SMA50 is plotted using completed candles; other chart intervals are view-only. Chart references depend on available warm-up history; they do not prove an order. History and Copy all include expandable original OB evidence or the first SMA50 rejection proof, with explicit sources. Native OB overlays shown on the SMA50 profile are display-only.

## Research and verification

These presets are retrospective candidates, not future profit promises. Original26-day OB second4h/$1.75: +$27.93 closed net, $14.98 marked drawdown at cap10. On the common21-day window, OB: +$28.53/$16.99; SMA50 first4h/$2: +$21.14/$13.92. Modeled fees/slippage are included; funding, capital/margin/liquidation, lot/tick constraints and true latency were not. Trailing was minute-close sampled. Optimization on these same data does not establish out-of-sample performance. Live thresholds are sampled gross P&L; fees/slippage and outages can change realized exits.

Production SMA50 state matched all149 first-rejection signals across8,950 completed4h bars from all50 saved crypto symbols; each generated proof passed the entry validator. The OB variant shares the previously verified244-signal state machine but has its own identity and default flag. Public fixture replay and synthetic tests cover checkpoint recovery, first-visit/crossing/separation rules, stale/invalid proof, independent presets, preserved edits, ignored opposite signals, per-coin trailing settlement and retained history. No production connection or real orders are used for these checks.

Verification completed: 860 unit/API/synthetic-execution tests passed; full desktop/mobile Chromium smoke passed, including both new selections, presets, unchanged symbols, explicit save feedback and editable trailing persistence. No JavaScript errors, overflow or activation requests. Python compilation, JavaScript syntax and diff checks passed. Test-generated baseline screenshots were restored; no production deployment or live setting changes were made.
