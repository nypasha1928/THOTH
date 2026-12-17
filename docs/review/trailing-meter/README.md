# Per-position dollar trailing meter display repair

The unified Trailing T/P renderer replaced the previous active peak/close-floor text with a short active/waiting label. This repairs that display and adds a native progress meter using the existing server-owned `coin_pnl_trailing` state and the position's pinned `dollar_trailing` settings.

Waiting shows progress toward the pinned activation amount. Active shows the server peak and close floor, and giveback used out of the pinned drop amount. A triggered state displays Close requested/awaiting settlement and a full meter. Active remains visible below the activation amount when the server latch remains active. No activation, stop, sizing, exit or order code changes. The configured $2 trigger is inclusive; polling can first show activation at $2.01. The UI never decides whether to activate or close a position.

`tools/check_trailing_meter_browser.py` passed desktop/mobile rendering checks using native `portfolio_trailing.advance` states at$1.50 waiting, exact$2 activation, $2.01, $1.96 giveback and $1.91 triggered. It checks pinned$2 settings against a different global$5 default. All live execution remained disabled; the rendered rows are explicitly labelled display fixtures and no orders are created. [Checks](checks.json).

JavaScript syntax and diff checks passed. Windows Docker Desktop and production deployment are not verified/performed. This is an original-THOTH UI-only change based on deployed6a9e56c.
