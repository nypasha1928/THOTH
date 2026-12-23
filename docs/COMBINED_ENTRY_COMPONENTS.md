# Independent combined-strategy entry components

THOTH original app only; Lab is a separate follow-up update.

In Settings, choose either the 60-hour OB/SMA profile or the 72-hour + CAKE/ENA profile. Under **Entry components**, select OB Strength 1h, SMA 50/200 30m, or both. Both remain enabled by default for existing configurations. To run OB alone, pause new entries, uncheck SMA entries, save settings & coins, review readiness, then enable entries when ready. At least one component must remain selected; use Pause to stop all entries.

Disabling a component prevents its new entries, including at the final order admission check. Disabled signals do not create entry conflicts. Existing positions retain source ownership, stops, trailing settings and original source exits; source data remains monitored for these exits. Source errors for an unused component do not block healthy enabled entries. If a held position's required source fails, account-wide admission still pauses while available exits continue.

The shared position cap, schedules, all-week exceptions, coin selection and risk settings remain unchanged. The Signal timeframes field shows the selected components. Changing defaults does not recalculate existing position protection.

The SMA cross + Trend Alignment profiles also expose their higher-timeframe trend filter as a separate optional checkbox. Its default remains enabled. Saving a change uses the existing retained-position handover so existing positions keep their original profile. The Sweep → CHoCH → Retest sequence remains the definition of its own strategy; it is not an OB/SMA entry-source combination.

These controls are configuration features, not a new profitability backtest. The earlier combined research totals describe both components enabled and do not automatically apply to customized choices.

Verification uses temporary databases and a fake exchange with real execution disabled. The browser check covers save/reload/re-enable, preserved positions and desktop/mobile widths 1440, 390 and 320 pixels. No production service, volume, credential mount or proxy configuration is changed by this patch.

## Separate SMA pullback timing

In the separate SMA cross profiles (15m or 30m preset, setup interval editable), **SMA entry timing** offers confirmed cross or **After cross: SMA pullback + rejection**. Selecting/restoring a profile in the UI stages pullback mode; saved configurations retain their existing timing until explicitly changed and saved. The OB/SMA combined profiles also expose an independent SMA entry timing selector and editable 30m-bar expiry, so OB entries can continue unchanged while SMA entries wait for a pullback. Saved configurations preserve direct-cross timing until explicitly changed. Disable SMA entries to run OB alone.

Pullback mode requires a completed cross, followed by a later completed setup candle touching the fast SMA (50 by default), closing back on the trade side, with a candle body in that direction. Shorts are symmetric. The first rejection consumes the setup; it cannot replay later because entry was paused or filtered. Another cross or a close across the slow SMA invalidates the setup. The editable expiry defaults to eight setup bars. The optional higher-timeframe filter and saved schedule apply to entry. Opposite completed crosses remain close-only exits, independent of entry timing. Entry proof is recomputed at admission. This is a new, unbacktested timing choice; the original direct-cross research does not establish its returns.
