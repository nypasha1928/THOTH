# Optional ATR Dynamic Action for per-position trailing

THOTH now offers **ATR · Dynamic Action** beside **Fixed amount (USDT)**, Percentage and Off in Trailing T/P. Existing saved settings, strategies, positions, entry permission, initial loss stops and account limits are not automatically changed. Existing strategy presets still load fixed trailing by default; ATR is an explicit choice.

## Using the option

Pause entries, open Settings → Trailing T/P, and select ATR · Dynamic Action. Selecting the method loads these editable defaults:

| Control | ATR default |
| --- | --- |
| Profit activation | +1 USDT gross unrealized P&L per position |
| ATR calculation timeframe | 1 minute |
| ATR period | 14 |
| ATR multiplier | 2.5 |

Supported ATR clocks: 1m, 5m, 15m, 30m and 1h. Period bounds2–200, multiplier greater than0 and at most20. The initial loss stop remains your saved setting, such as $0.50; ATR selection does not resize positions or modify it. Save settings & coins explicitly. Defaults apply to NEW positions only. Reload preserves custom values. Restoring a strategy preset restores its fixed-trailing defaults; ATR can then be selected again.

For an existing position, use Positions → Edit → ATR, review the values and apply to that position. The request uses the position identity and revision to reject stale/conflicting edits. It starts a new trailing cycle while retaining its current verified exchange stop. Other positions and the defaults remain unchanged. Choosing Off or another method retains a stop already tightened on the exchange; it does not remove or loosen protection. Pending close obligations and unverified stop updates cannot be cancelled by an edit.

The Positions row shows method, trigger, ATR period/multiplier/clock, current ATR distance in USDT and percent, target price, verified exchange price, gross P&L floor, peak and a giveback meter. Data outages are shown beside the position rather than silently presenting stale ATR as current.

## Trigger and action are separate

Before +$1, the initial stop and other configured exits remain in force. At the first successful monitoring sample with gross unrealized P&L >=the trigger, ATR latches active. It does NOT wait for +$2. There is NO automatic $0.50 breakeven stage, +$0.25 profit floor or late $2 stage. Independently enabled breakeven, fixed TP, combined trailing and strategy/account exits remain independent and can close a position first.

ATR gives a **price distance**, not a profit amount: distance=ATR14 ×2.5. Approximate USDT giveback=distance × current position quantity. Do not multiply by leverage again. The same ATR settings produce different dollar distances on different coins and position sizes.

For a $50 notional long entered at100 with quantity0.5, ATR0.20 and multiplier2.5 give a price distance0.50, or $0.25 gross P&L. At highest reference price102.40, the candidate stop is101.90, corresponding to approximately+$0.95 gross profit. Exchange tick rounding applies. Fees, slippage and gaps affect the realized result.

A wide ATR distance can leave the stop below entry even after activation; activation does not lock the trigger amount or guarantee positive profit. The original verified loss stop remains the minimum protection. No method predicts the ultimate top/bottom.

## Calculation and exchange execution

Long target=max(original loss stop, prior verified/pending ATR stop, favorable reference high −multiplier×ATR). Short uses the mirrored minimum and favorable low+distance. The ratchet never moves backward when ATR expands. Decimal math avoids floating-point rounding pushing a target one tick farther than intended.

ATR is Wilder-smoothed from completed consecutive public Bybit traded-price candles, with up to1000 bars for warmup. Forming/future candles do not affect ATR. The favorable reference combines current verified mark-price samples and available completed-candle highs/lows after the position or edited cycle began; a candle starting before that cycle is excluded. Favorable reference and activation are persisted. Partial entry-minute extremes are not invented. Data unavailable during an outage can contain unobserved extremes, so this is not tick-perfect peak capture.

Activation and retracement checks follow THOTH's existing sampled account monitor; the ATR calculation clock is independent of the entry strategy and Chart-page display clock. Thus OB1h + SMA30m entries remain those clocks when ATR1m is selected. Public last-trade candle prices and Bybit mark prices can differ; protective orders trigger on MarkPrice as existing THOTH stops do.

After activation, a tighter target is written using the existing trading-stop path and verified through an independent position readback. A target already crossed by the current mark creates a durable reduce-only close obligation for that coin instead of placing an invalid stop. It never requests close-all or enables entries. Ownership, quantity and pending-stop checks remain in force; ambiguous successful acknowledgements are reconciled by readback. Unconfirmed protection follows the existing symbol-block/position-close safety path.

ATR candle IO is asynchronous: two workers, at most four pending requests, bounded128-entry cache, one fresh calculation per coin/clock/period/boundary, with15-second error backoff. Account monitoring does not wait on public candle downloads. A candle outage prevents a new ATR calculation; the last verified exchange stop remains active and cannot loosen. Other risk management continues. Fresh data resumes the same ratchet.

## Recovery and compatibility

The owner retains its entry-time trailing config. Changing defaults cannot alter an existing position's method, activation, peak or stop. Switching entry strategies keeps original source ownership and ATR management for protected positions. Restarts require the existing manual entry reactivation flow; risk recovery does not enable new entries.

Config, ATR state, peak, verified/pending stop, revision and any ATR close obligation are checkpointed into the existing execution journal as well as supervisor state. Re-adoption can recover the same ratchet instead of resetting it. The stop intent is persisted before writing to the exchange. No new service, port, Compose file, credential mount or data volume is introduced. Existing SQLite tables carry additional JSON metadata, without a schema migration. Use the normal stopped-volume backup before deployment; older images cannot interpret new settings without a compatible configuration/data rollback.

New defaults API fields: `coin_pnl_trailing_action` (`fixed`/`atr`), `coin_atr_timeframe`, `coin_atr_period`, `coin_atr_multiplier`. Activation remains `coin_pnl_trailing_activation_dollars`. Position editing supports method`atr`, `activation_dollars`, `atr_timeframe`, `atr_period`, `atr_multiplier`. Legacy owner records without action fields remain fixed. Simultaneous new ATR and percentage defaults are rejected; legacy fixed+percentage configurations remain readable. The legacy minimal paper Engine explicitly rejects ATR rather than pretending to implement it; the account supervisor executes it.

History may label an exchange-filled stop as Exchange stop/close when its exact external cause cannot be established. Trailing diagnostics retain the ATR configuration and last sampled state. Fallback software closes use ATR Dynamic trailing stop.

## Validation and research limits

`tests/test_atr_dynamic.py` covers completed ATR/warmup, stale/invalid/gapped data, decimal stop rounding, dollar activation, long/short ratchet, bounded/nonblocking IO, cache cleanup for closed positions, verified writes, scoped exits, default preservation, per-position edits/revisions, strategy handover, restart/re-adoption and ambiguous/failed stop updates. Existing fixed-trailing and legacy controls remain covered by the regression suite.

`tools/check_atr_dynamic_browser.py` checks optional defaults, customization/save/reload, one-position review/apply, strategy-default restoration, unchanged other positions, meter visibility, outage display and1440/390/320 layouts. Screenshots in `docs/review/atr-dynamic-action/` use a PRIVATE FAKE EXCHANGE: the dashboard's live-mode header is not evidence of live funds or a real order.

The defaults match the plain ATR parameters studied on previously reviewed minute data; those studies did not establish a consistent profit advantage. The research's minute-close software-fill proxy is different from continuously resting verified exchange stops. Functional tests establish execution behavior and recovery, not profitability, live fill quality or unseen-data validation. No real exchange order, merge or production deployment is part of this change.
