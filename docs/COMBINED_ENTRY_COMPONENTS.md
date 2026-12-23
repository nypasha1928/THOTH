# OB schedule profiles and separate SMA entries

The two OB schedule profiles are now named **OB Strength 1h · 60 Hours/Week** and **OB Strength 1h · 72 Hours + CAKE/ENA All Week**. Selecting either stages OB entries enabled and SMA entries disabled. Saving always writes OB-only entry settings for those profiles; they no longer expose an SMA entry checkbox or timing selector. New model defaults also disable the combined SMA component.

The separate 15m/30m SMA profiles are in the Moving Average group, with confirmed-cross or cross → fast-SMA pullback → completed rejection timing and optional trend alignment. Their periods, setup timeframe, expiry and risk controls remain editable. Pullback timing still needs a profitability backtest.

## Existing saved accounts

No settings are silently saved or trading activated. If a paused account has legacy SMA entries enabled, opening Settings stages OB-only values and marks them unsaved. Enable is blocked by the existing unsaved-settings check until the user saves. An account with entries still running must pause first. Explicit legacy source settings remain readable for position recovery and historical regression; the OB-profile GUI cannot add or re-enable SMA entries.

Keep the original strategy identifiers, ownership proofs, journals and source exit logic. Existing SMA positions keep their original opposite-cross exits, stops and trailing configuration. Existing OB positions keep their original management. Saving the OB-only source selection neither closes positions nor changes their sizes or protection. Shared schedules, the selected all-week exceptions, coin selection, account protections and position limits remain unchanged.

THOTH original app only. Lab remains a follow-up deployment. No production service, proxy, data volume or credentials are changed by preparing this patch.

## Verification

Fake-exchange native tests cover OB-only defaults rejecting new SMA entries, legacy source-owned exits, source selection, schedules and protection. The browser check covers both labels, separate SMA grouping, no SMA source control in OB profiles, save/reload, legacy saved-settings migration with activation blocked until save, retained positions and 1440/390/320px widths. Run tools/check_ob_schedule_profiles_browser.py (the older combined-components check delegates to it).
