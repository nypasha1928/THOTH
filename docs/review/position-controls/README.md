# Original THOTH position-control review

Repository: `nypasha1928/THOTH`, branch `codex/volatility-preview`.
Built on the deployed dial review `a2744744cbfc24bc9a71b7f0789164a380d7336f`.
This update is not a customer-repository replacement or a production deployment.

## Four requested changes

1. **Unified Trailing T/P.** Settings offers Off, Percentage or Dollar amount (USDT), with activation/pullback fields for the selected method. Percentage activation and distance each retain their explicitly labelled price/initial-margin basis. Fixed T/P remains a separate USDT target; combined account trailing and breakeven remain separate. Existing configurations with both per-position methods enabled are shown as “Both · existing configuration (preserved)” rather than silently disabling either.
2. **Button-based LIVE activation.** The operator reviews saved trading settings and clicks Enable LIVE in the existing dialog. No typed phrase field is shown. The existing authenticated endpoint and server acknowledgement remain; server enablement, credentials, account ownership/margin/IP checks, strategy-reference policy, schedules and risk checks are not bypassed. The button prevents duplicate concurrent submissions.
3. **Per-position actions.** Each managed position has Close position and Trailing T/P → Edit. Close all remains available. Closing one position sets a durable symbol-only reduce-only exit obligation through the existing execution journal. It does not select other symbols or disable global entries. Subsequent independent strategy signals and existing account protections still apply. Opening/cancelling the review sends no order.
4. **Compact saved symbols.** The Settings-only saved-symbol card spans one compact row above the two settings columns. It no longer stretches beside the full risk form. The expandable symbol list and edit action retain their original DOM identities and behavior.

## Defaults versus current positions

Price trailing was already captured per position. Dollar trailing is now captured per entry too. Existing managed positions pin their current dollar configuration when loaded; their peaks and triggered obligations are preserved. Changing defaults applies to new positions only. Unadopted pending entry orders must reconcile before dollar defaults change, so an older pending fill is not silently assigned new settings. Newly submitted entry journals carry the selected dollar defaults through fill/restart.

Per-position Edit uses the position's entry identity and trailing revision. It has draft → review → apply steps. Stale identities/revisions, changed side/size/entry, unresolved stop writes, unverified exchange stops and pending close obligations are rejected. A method change intentionally starts a new untriggered trailing cycle for the selected position only. The last verified Bybit stop stays in place, even when choosing Off or Dollar amount; the API does not send stop-removal or stop-loosening requests. Percentage trailing can subsequently tighten it through the existing verified-stop path. The response displays the new position method immediately, before the next monitor poll.

Close requests are ownership checked against a fresh exchange position read, use the existing deterministic close identity/retry handling, and survive acknowledgement failure/restart. Other positions' owners/configuration are left untouched by the scoped action. Existing daily/account protections may independently act on the account; “close one” does not override them.

New data is stored in the existing per-owner JSON payload; there is no replacement database, volume or credential path. Historical rows are retained. The API snapshot now includes position identity, revision, effective dollar configuration and close-pending state for the authenticated UI. These identifiers are trade identities, not API credentials.

## Validation

- Full Python regression suite: **892 tests passed** after the final position-response fix. Includes twelve new fake-exchange/API tests for symbol-only closing, duplicate requests, stale identities/revisions, default/migration preservation, restart durability, per-position edits, stop retention, pending-close protection, finite-value validation and cross-origin rejection.
- The prior diagnostics-reset test now verifies default changes preserve existing peaks, then exercises the new explicit per-position edit before checking reset/close-error evidence. It does not remove close-error coverage.
- Production activation-gate tests still pass. Original volatile/Fed GET endpoints remain display-only.
- Headless Chromium at desktop1440px and mobile390px/320px exercises the actual scoped local API against a **stateful fake exchange**: save unified defaults, preserve both open positions, cancel/confirm a single close, settle only that symbol, review/apply an edit, reject a concurrent stale edit, and activate via buttons without typing. No close-all request is made.
- Functional browser testing uses an ephemeral fake-enabled supervisor to exercise buttons. Its transport is a fake exchange and its credentials are literal fixtures. The application's original production object stays disabled, uses a disposable database, and remains unchanged. No production host, real credentials or real exchange order endpoint is used.
- Existing desktop/mobile volatility/Fed browser checks also pass, including gauge expansion, readonly flows and no trading mutation requests in that suite. JavaScript syntax and whitespace checks pass.

Reproduce in an isolated checkout with the project runtime dependencies plus its existing test/browser tooling:

```bash
.venv/bin/python -m unittest discover -s tests -q
node --check web/app.js
node --check web/position-controls.js
.venv/bin/python tools/check_position_controls_browser.py
.venv/bin/python tools/check_volatility_browser.py
```

The browser scripts require Playwright and `/usr/bin/chromium`. Some managed sandboxes require local event-loop/socket permission. Screenshots are fixture evidence, not proof of real-account stop/order execution. Windows and actual Bybit order execution were not tested.

## Deployment and rollback boundary

Production has not been changed by this work. The three Compose files, volume name and credential mounts are unchanged. Stage/build/backup/restart through the existing production walkthrough; verify recovered positions and exchange protection before resuming entries.

Older builds do not understand independently pinned dollar-trailing settings. A code-only rollback after using new defaults or per-position edits can no longer preserve a mixture of position settings in that older engine. Reconcile this explicitly before rollback; do not restore an old account-state backup over current exchange positions. Immediately reverting before using the new controls has a different risk profile from reverting after independent settings have diverged.

The proposed one-hour volatility meter remains pending; this update retains the existing five-minute meter.

[Compact Settings](desktop-settings.png) · [Position actions](desktop-positions.png) · [Trailing review](desktop-trailing-review.png) · [Mobile390](mobile-settings-390.png) · [Mobile320](mobile-settings-320.png)
