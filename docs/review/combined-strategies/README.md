# Combined Strategies review — original THOTH

Adds **Combined Strategies → OB Strength 1h + SMA 50/200 30m · 60 Hours/Week** to the original THOTH strategy selector. Based on `7c030bf09dcda33c31ced2289eadda312027349b`, preserving the existing daily allowance reset, position controls, saved-settings feedback and retained-strategy management. This is a review branch, not a production deployment.

## Defaults and signals

| Setting | Default |
| --- | --- |
| OB source | Native completed UTC 1h formations; existing frozen all-50 per-coin raw-width minimums |
| SMA source | Completed 30m SMA50 crosses SMA200; 201 consecutive closes; strict cross; equality blocks |
| Allocation | One shared limit of 10 positions, one position per coin; either source may use every free slot |
| Market notional | $50 per new position |
| Gross hard stop | $0.50 per new position |
| Per-coin P&L trailing | $2 activation, $0.10 giveback from peak |
| Breakeven, basket trailing, fixed T/P, percentage trailing | Off in the new-position preset |
| Opposite signals | Close only, never automatic reversal |
| Dynamic trailing | Not added: the preceding matched combination did not establish an improvement |

Position value, cap, stop and trailing defaults remain editable after selection and save. Reselecting the profile stages its defaults; it does not save or activate orders. Existing account risk controls remain available. When switching with positions retained, the established handover flow preserves shared account protections rather than silently resetting them. Leverage is the saved account value; it is not changed by this preset.

The OB component does not apply the volatility filter. Its opposite formation closes an OB-owned position at the original entry minimum × 32/33. An opposite SMA cross closes only an SMA-owned position. The entry source and timeframe are stored in the execution journal before submission and recovered with the position. Stops, trailing configuration and peaks remain associated with the existing position. Simultaneous conflicting eligible directions skip the coin; agreement creates one OB-owned position. Across coins at the same decision, OB entries have priority, then saved symbol order. There is no reserved five/five allocation.

## Entry schedule — New York, including DST

| Days | Permitted hours |
| --- | --- |
| Wednesday, Thursday | All 24 hours each day |
| Monday, Tuesday, Friday | 16:00–16:59 and 21:00–21:59 |
| Saturday, Sunday | 04:00–04:59, 08:00–08:59 and 23:00–23:59 |

This totals 60 local hours in an ordinary week. Additional saved account windows and risk controls can restrict entries further. Source-owned opposite exits, exchange stops and trailing management remain active outside entry hours. Entry decisions expire after 90 seconds; blocked signals do not wait indefinitely for capacity. A close consumes that coin's current half-hour decision. The hourly exit proof remains available through its source hour, including the intervening half-hour.

Both sources are fetched and validated separately. Missing/stale/gapped inputs block that coin's entries. Held-source failures also block new account admissions, while a healthy component can still issue its own exit. Native OB checkpoints persist; SMA uses the causal 201-bar window. Chart arrows show individual source references, not reconstructed combined-account fills.

## Change strategy while keeping positions

Pause **new entries**, select the strategy, review and save. Changes to or from this combined profile retain protected open positions automatically. No close or resize is submitted by the switch. Existing positions retain their original signal strategy, stop, trailing configuration and ownership. Their symbols need not remain in the new entry selection. The new strategy cannot reuse a held coin, and retained positions count against the account-wide cap.

The established safety checks still require recovered management, verified exchange stops and settled pending orders/closes. A restart pauses entries; recovery and the original strategy's exit monitoring continue. Normal readiness and activation gates remain in place. The legacy minimal `Engine` paper simulator rejects this multi-source profile explicitly; the original THOTH account supervisor, including Lab's simulated transport, is the supported execution path.

## Validation

All exchange interaction in the checks uses an in-process fake exchange. Real execution stays disabled for the application under test. No production server, credentials, running container, data volume or proxy route was accessed or changed.

- Full regression suite: **942 tests passed**; final focused suite **21 tests passed** and retained-management suite **13 tests passed**. Commands: `PYTHONPATH=tests python -m unittest discover -s tests -q`.
- Focused cases: preset edits; exact winter/summer schedule; true 50/200 cross and forming-bar exclusion; conflict/agreement; OB priority; shared ten-slot allocation; source-owned relaxed exits; expiry; partial source outage; native runner/checkpoint recovery; journal re-adoption; restart pause; preserved stop/trailing defaults; fixed trailing activation/close; strategy handover and same-decision close suppression.
- Browser: `python tools/check_combined_strategies_browser.py`; grouped selector, 60h label, edited save/reload, draft-only reselection, original protected position preserved, no extra orders, desktop 1440px and mobile 390/320px, no horizontal overflow or browser errors.
- Browser evidence: [JSON](browser-checks.json), [desktop settings](desktop-settings.png), [desktop positions](desktop-positions.png), [mobile settings](mobile-settings.png).

These checks verify implementation and recovery behavior. They are not a fresh profitability test, a real-exchange fill test or a guarantee of matching historical results. Fees, slippage, funding, exchange limits and saved account protections affect realized behavior. Production deployment, entry activation and any changes to THOTH-customer or the running Lab/Review sites are outside this review change.

## Save → Enable feedback correction

The combined profile was omitted from the frontend `collectOrderBlockSettings` formations-only list. The server correctly persisted `order_block.filter_breaks=false`, while the rendered form collected `true`. Signature comparison therefore marked an unchanged saved form dirty and redirected Enable back to settings. The collector now agrees with the existing server normalization. No execution logic or account data changes.

The browser check now explicitly verifies that saving and reloading leave the form clean, the saved-selection button is disabled, and Enable opens the confirmation dialog without another save. It closes the dialog without activating entries; the existing protected position remains untouched.

## Editable coin choices and one explicit save

The all-50 catalogue now remains independent of the saved selection. Previously a saved subset became the catalogue itself, hiding excluded coins after reload. All supported coins remain available to select again, while a saved subset stays a subset. The load-default button correctly identifies 50 candidates. Both save buttons now say **Save settings & coins** and use the same existing settings transaction. Selecting a subset, clearing a draft or selecting all never saves or enables entries by itself.

The browser check removes SOL through its actual checkbox, edits position value, saves both together, reloads the 49-coin selection, adds SOL back, clears/selects all in the draft and saves through the other settings button. It verifies the old protected position is unchanged, live entries remain paused, and excluded coins remain selectable.

The combined profile labels its settings field **Signal timeframes: OB 1h + SMA 30m**. Both sources run independently at their own closed-bar boundaries. The field does not select a single shared signal timeframe; changing the chart interval is display-only, and the 60-hour schedule controls entry eligibility. Other profiles retain their normal Strategy timeframe label.
