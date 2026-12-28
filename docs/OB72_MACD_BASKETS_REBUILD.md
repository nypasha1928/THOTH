# OB72, MACD and selective combined exits

## Strategy defaults

- OB Strength 1h: strict 72 New York entry hours, default 50-coin universe,
  maximum 50 positions, $100 market value per position, $0.50 gross stop,
  fixed per-coin trailing $2 activation / $0.10 giveback.
- OB72 is OB-only. Preset normalization prevents inherited SMA-entry flags
  and removes all-week exceptions. Risk settings and coin selection remain editable.
- OB72 hours: Wednesday and Thursday all day; Tuesday and Friday 16:00–24:00;
  Monday 16:00–17:00 and 21:00–22:00; Saturday and Sunday 04:00–05:00,
  08:00–09:00 and 23:00–24:00. America/New_York handles DST.
- MACD: completed 30-minute candles, EMA 12/26 with signal EMA 9, current
  UTC daily-open permission, Thursday New York entries. Defaults: maximum
  10 positions, $50 market value, $0.50 gross stop, fixed per-coin trailing
  $2 activation / $0.10 giveback. Periods, filter switches, risk and coins
  remain editable.
- Daily permission uses the opening price of the first source candle at
  UTC midnight. It does not use a future daily close. At the midnight
  boundary, daily-filtered entry permission is neutral.
- Opposite MACD exits are independent of daily permission and entry hours.
- Combined trailing is off by default for both new profiles.
- These are implemented candidate settings; the historical dataset was not
  rerun in this server rebuild. No live profitability is asserted.

## Combined trailing

The trigger still measures combined unrealized P&L across winners and losers.
The legacy Close all mode remains the default.

Additional modes:
1. Close only profitable positions, using estimated net P&L after configured
   entry/exit fees and estimated exit slippage.
2. Close only positions with favorable unleveraged price gain strictly above
   an editable threshold, default 50%. Exactly 50% is excluded. This selects
   the whole position; it is not a partial-quantity sale or leveraged margin ROI.

Selection is saved before close requests. Eligibility is checked again before
submitting a selected close; an ineligible position is released to its original
management. Already-submitted closes retain their durable order identity.
Actual fills and costs can differ from eligibility estimates.

Excluded positions keep normal stops, per-coin trailing and strategy exits.
The 50% option does not disable a per-coin exit that could occur earlier.
Account-wide risk protections remain independent.

Pending selected closes block new entries and settings changes until settlement.
The basket rearms after settlement with a guard through the settlement minute;
it does not permanently pause entry permission or require all losers to close.
A restart retains the existing manual recovery/activation controls.

## Position ownership

Existing positions retain original strategy ownership and protection when
switching entry strategies. The fake-exchange execution test verifies MACD entry
followed by an OB72 switch without submitting a close for the protected position.

## Verification

- 133-test regression suite: passed after OB-only normalization hardening.
- Five supervisor execution tests: passed, including MACD entry/handover,
  selective full-quantity closes, strict gain boundary and restart identity.
- 39 DOM control checks: passed.
- Six JavaScript syntax checks: passed.
- Updated application import: passed with live execution disabled.
- Execution tests use a fake exchange and network-disabled containers.
- DOM checks use JSDOM, the native field helper and a stub base form. They
  do not replace a full visual review or post-deployment operator checks.

## Deployment boundaries

Prepared in /opt/thoth-development on codex/ob72-macd-basket-rebuild.
No deployment, merge or real-order activation was performed.
The original checkout, existing three Compose files, Caddy routes, account
volume and credential mounts must be preserved during any later deployment.
No CSS or stylesheet changes are included.
THOTH-customer, Review and Lab are not updated by this branch.

## Script-loading correction

The three added scripts now use defer, matching app.js and the existing helpers.
Their URLs use cache version rebuild-2. Four regression tests verify deferred
execution, dependency order, cache version and asset presence. Authentication,
trading code, CSS and deployment configuration are unchanged by this correction.

## Strategy draft-rendering correction

New strategy selection now uses an explicit draft-rendering bridge. The normal
renderer continues to reload saved settings; the bridge supplies draft settings
without changing the saved account model. Preset selection preserves unrelated
unsaved settings through the existing collector.

The UI fixture now models the saved-settings reset behavior and uses the actual
draft bridge and native configuration-source expression. Its 42 control checks
pass. Script-loading tests pass with updated cache versions. This correction
does not change trading logic, account data, CSS or deployment configuration.

## Combined trailing mobile width

Scoped width constraints prevent the new Combined Trailing select and numeric
fields from expanding their settings column. Labels can wrap, and controls use
border-box sizing within the available width. Existing colors, other sections
and trading logic are unchanged. The stylesheet URL is versioned for refresh.
Confirmation on the user's mobile screen is still required.

## Required update-workflow follow-up

Still pending: a repeatable guarded updater, external research-data backups,
and real-browser release checks covering selection, editing, saving, refresh
and mobile viewport overflow. These must be prepared and tested separately;
they are not claimed as implemented by this release.
