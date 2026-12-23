# Three editable Combined Strategies presets

Original THOTH adds three experimental profiles under **Combined Strategies**, alongside the existing OB Strength 1h + SMA50/200 30m strategy. These are separate selectable methods, not three concurrent strategies and not additional OB legs. Installing this change does not select a profile, save settings, enable entries, or deploy anything.

| Preset | Setup clock | Second clock | Entry rule | Opposite-signal exit |
| --- | --- | --- | --- | --- |
| SMA cross + Trend Alignment · 30m | Closed 30m | Closed 1h | SMA50 crosses SMA200; hourly close and SMA200 slope agree | Opposite closed 30m crossover, regardless of hourly permission |
| SMA cross + Trend Alignment · 15m | Closed 15m | Closed 1h | SMA50 crosses SMA200; hourly close and SMA200 slope agree | Opposite closed 15m crossover, regardless of hourly permission |
| Sweep → CHoCH → Retest · 30m | Closed 30m | Closed 5m | Prior sweep, confirmed counter-trend structure break, then rejection retest of the broken swing | Opposite confirmed closed 30m CHoCH, without requiring an entry sweep/retest |

## Shared default risk and hours

Each selection loads an editable draft: $50 **notional** per position, maximum 10 concurrent positions, $0.50 gross per-position stop, $2 gross per-coin P&L trailing activation, $0.10 giveback. Fixed take profit, percentage trailing, breakeven and combined basket trailing are off. These presets retain fixed trailing as their researched default. Optional [ATR Dynamic Action](ATR_DYNAMIC_ACTION.md) is separately selectable; the research results here do not cover custom exits. Existing account leverage, margin mode, credentials and account-wide protection limits are preserved. Fees/slippage can make realized losses larger than the stop setting.

The default **60 entry hours each week** use America/New_York local time, including daylight saving changes:

- Wednesday and Thursday: all 24 hours each.
- Monday, Tuesday and Friday: 16:00–16:59 and 21:00–21:59.
- Saturday and Sunday: 04:00–04:59, 08:00–08:59 and 23:00–23:59.

Existing saved account trading windows may restrict entries further. Stops, trailing and original-strategy exits continue outside entry hours. The profile schedule toggle is editable; disabling it permits all-week entries subject to account windows. **All-week entries have not been backtested for these presets.** Full continuous historical data was used for indicator calculations and exit management; that does not mean all-week entry permission.

The shared account cap includes retained positions. Signals blocked by hours or capacity are not queued for later replay. New entries require a decision no more than 90 seconds after its completed candle, rechecked immediately before submission.

## Editable defaults and saving

Pause entries before changing saved settings. Select the profile, choose coins, edit risk and signal parameters, and use either **Save settings & coins** button. Selection and **Restore this profile’s defaults** only edit the draft. Successful save dims the save controls; reload preserves custom values. The default coin list is the previously studied 50-coin crypto list; supported custom selections remain available, without a claim that research results apply to them.

SMA periods and structure parameters are editable. Structure defaults: 3 confirmed pivot bars on each side; a qualifying sweep in the preceding 6 setup bars; retest expiry 8 setup bars. A setup cannot confirm on its origin candle. The first subsequent closed confirmation candle must touch the broken level and close away in the new direction with a matching candle body. An opposite CHoCH or close through the original opposing swing invalidates it. A consumed retest is not replayed after restart.

The setup timeframe can be 5m, 15m, 30m, 1h or 4h. Its second clock is derived and shown explicitly:

| Setup | SMA trend clock | Sweep retest clock |
| --- | --- | --- |
| 5m | 15m | 1m |
| 15m | 1h | 3m |
| 30m | 1h | 5m |
| 1h | 4h | 15m |
| 4h | Daily | 1h |

Changing parameters or clocks leaves the original research preset. Trend SMA200 needs 201 completed consecutive higher candles; unavailable history prevents new entries. Forming, stale, off-grid or gapped candles cannot supply entry proof. If the trend/retest feed fails while the setup feed remains healthy, raw opposite setup signals can still close existing positions. A retest-feed outage discards pending entry setups so missing observations cannot invent a retest. A damaged structure checkpoint stops that signal stream for explicit recovery rather than silently restarting its state.

## Existing positions and restart recovery

When changing strategy, setup timeframe or signal parameters, the existing handover workflow pins protected positions to their original configuration and indicator checkpoint. No order closes merely because a different profile is saved. Original stops and trailing configuration stay attached to each owner; its original signal monitor continues, and new entries use the newly saved profile. Pending/unprotected operations must settle before handover. The same coin cannot acquire a second position while already managed.

The execution journal stores the entry proof, originating setup identity and original configuration. Re-adoption after a restart preserves ownership and protection settings. The bounded structure checkpoint is persisted separately in the existing candle database, including retained namespaces. No schema migration or new service is required. The legacy automatic-paper Engine rejects these multi-clock profiles; the production/testnet supervisor and Lab's simulated exchange adapter use their two-clock runner.

The Chart page offers 15m candles, and strategy settings include a permanent 15-minute setup option. Each new profile also offers **Open setup chart**, which opens the current draft setup interval without saving settings or enabling trading.

Chart arrows show **source references**, not proof of a trade: a single chart does not reconstruct the higher-clock permission or retest stream. The chart interval does not change saved execution clocks.

## Evidence and limits

`tests/test_entry_profiles.py` covers defaults/customization, proof freshness, completed candles, gaps/outages, durable structure checkpoints, non-replayed setups, protected synthetic fills, journal recovery, and original exit management after handover. Browser checks cover all three presets, one-save coin/risk changes, reload, restoring drafts, unchanged existing positions, the existing OB+SMA flow, and widths 1440/390/320.

An optional historical equivalence check is available as `tools/check_entry_profiles_research.py --cache <archived-array-folder> --research-signals <archived-signals.py>`. It needs numpy and the original archived research arrays; these private datasets are not committed. Across all 50 coins, native structure/retest decisions match the research over 140,700 30m bars and 4,641 CHoCH events. Native SMA15/30 crossover/alignment matched 402,100 eligible source decisions, including 2,343 crosses with full higher-clock history. This verifies implementation parity, not additional profitability or independent validation.

These are experimental research presets. The previously selected 60 hours and candidate choices require unseen-data validation. No real exchange order was submitted during validation. No production deployment or merge is part of this change.
