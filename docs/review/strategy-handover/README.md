# Keep open positions when changing strategy

Original repository `nypasha1928/THOTH`, based on deployed `4e03881984b32cc24ab8d81ec2fe80008f220f3e`. This change is opt-in. It does not activate orders, switch the live account by itself, or close positions on a settings save.

## User flow

Pause new entries. Select the entry strategy and check **Keep open positions on their original strategy** in Settings. Review the defaults and save. Existing protected positions stay owned by the account supervisor, with their original entry identity, stop, TP and per-position trailing unchanged. Their original effective strategy configuration and signal/gate state are saved for exit management. The selected strategy applies to new entries. A held coin remains unavailable for a new entry until its old position is flat and reconciled. The current position cap counts both retained and newer positions.

Margin-mode changes still require flat positions. Unverified/missing stops, unresolved entry orders, pending closes or account recovery errors reject handover; wait for reconciliation rather than closing protected positions merely to change strategy. Leaving the checkbox off preserves the previous close-first guard and the existing explicit migration rules.

Daily loss, equity trailing, portfolio loss, combined/basket trailing and cooldown parameters remain shared across positions and are carried forward during handover. They can still be changed explicitly afterward. General account protections and scheduled account-wide exits remain applicable to all positions. Per-position BE, SMA/OB signal exits and their settings use the retained snapshot; explicit per-position trailing edits remain available.

A retained strategy can close but cannot open or reverse into another old-strategy trade. A source reverse event therefore closes the retained position only; any later opening must come from a fresh selected-strategy signal. The new entry profile's signals cannot close a retained position. Positions and Settings identify retained exit management and its worker state.

## Implementation

`retained_management.py` provides persistent exit sessions and a single bounded management loop. It reuses the native Runner and native account signal logic, with an exit-only view: new entries and activation are disabled, account configuration is never replaced, and every close delegates to the sole ownership-checked account supervisor. Primary and minute-confirmation checks run for old sessions, including delayed signals. Source detector/checkpoint/price state is namespaced per retained session and seeded from the existing checkpoint/latest analysis; raw candle facts remain shared. Returning to a previously used strategy cannot overwrite retained detector state. Pending new-entry/reversal tokens are discarded on handover, while source exit/gate cursors persist. Empty sessions are removed when positions settle.

The account risk thread continues independently. Recovery restores saved session configurations and protected owners with entries paused. Current strategy selection, new-position sizing and position limits remain account-controlled. No per-session credentials or second independent order owner is created.

## Validation

905 native regression/handover tests passed (including13 new handover tests). JavaScript syntax, Python compilation and diff checks passed. The Cloud Docker image built and passed an offline live-disabled import/options smoke check.

The focused tests cover all43 selectable configurations accepting a switch around a controlled protected position; original configuration, position identity, verified stop and dollar trailing preservation; fresh missing-stop/pending-close rejection; current-profile signals ignored for old positions; original relaxed OB close-only exit; controlled candle-to-exit via the retained worker; source checkpoint isolation; original staged closed-minute exit; BE after handover; new entries on a different coin and the shared cap; independent successive handovers; restart recovery and cleanup when flat.

The profile matrix is a configuration/ownership test, not exhaustive candle-to-fill verification of every strategy branch. Actual exchange execution and Windows Docker Desktop are not verified here. All automated orders use a private fake exchange. Desktop/mobile browser evidence shows selecting/saving the volatility profile while the original protected position and its exchange stop stay unchanged. [Browser evidence](browser-checks.json).

## Deployment and rollback boundary

Production has not been changed by preparing this branch. Existing live Compose files, data volume and credential mounts are unchanged. Deployment should retain the established paused-entry, stopped-volume-backup and app-only restart workflow.

Once retained sessions exist, older builds do not know how to manage those separate signal exits. Keep a compatible build until those positions close naturally, or perform a separate reviewed migration. Do not restore an older database backup against a changed live exchange account. Before first use, verify the existing positions/stops and the retained worker health after restart. New entries remain manually controlled.
