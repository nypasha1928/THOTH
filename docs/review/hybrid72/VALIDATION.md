# Validation

All functional checks use isolated temporary databases and private fake exchanges, with real account execution disabled. No server, production database, credentials, Compose file, proxy route or existing remote branch was modified.

- Full native regression suite: 1013 tests passed (251.185 seconds).
- 22 focused mixed-schedule tests passed, including inherited source ownership, shared cap, journal recovery, runner source clocks, protected-position handover, stop snapshots, direct admission, empty/unselected exceptions, custom-window priority and final submission-boundary recheck.
- Chromium workflows passed at 1440, 390 and 320 pixels: editable watchlist/risk/exception list, atomic save, dimmed saved button, persistence after reload, ATR option, signal timeframe label, chart policy notice, and retained position identity/protections. See browser-checks.json and screenshots.
- Existing three combined-profile browser workflows passed: defaults, edits, save/reload, chart timeframe, retained positions and mobile widths. The original 60-hour profile still defaults to the $2 fixed trail.
- Runtime/research schedule parity: 60,480 minute/symbol checks across winter and summer weeks passed. All 50 runtime OB strength thresholds equal the frozen research input catalogue.
- All 12 mixed portfolio simulations passed symbol-hour eligibility and shared cap10 assertions. Research summary and limitations are in RESEARCH.md.
- Python compilation, JavaScript syntax checks and git diff whitespace check passed.

This review is stacked on ATR Dynamic Action commit b4ce69ff150a535cae167143e25d7a7a18e607b6 (draft PR #171). Neither PR is merged or deployed by this workflow. Historical simulation is not live execution equivalence or unseen validation.
