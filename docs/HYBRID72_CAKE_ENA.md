# OB Strength 1h + SMA 50/200 30m · 72h + CAKE/ENA All Week

Select this new option under **Combined Strategies**. The original 60-hour strategy remains a separate choice. This profile builds on the optional ATR Dynamic Action implementation; neither change is deployed by preparing this branch.

## Entry hours: America/New_York, DST aware

| Day | Standard watchlist entry hours |
|---|---|
| Monday | 16:00–17:00 and 21:00–22:00 |
| Tuesday | 16:00–24:00 |
| Wednesday | All day |
| Thursday | All day |
| Friday | 16:00–24:00 |
| Saturday | 04:00–05:00, 08:00–09:00, 23:00–24:00 |
| Sunday | 04:00–05:00, 08:00–09:00, 23:00–24:00 |

Start inclusive, end exclusive. Total 72 hours. **CAKEUSDT and ENAUSDT default to all-week entry permission only if selected in the saved trading watchlist.** Edit the comma-separated all-week list to change exceptions; empty means no exceptions. Unsupported or duplicate names are rejected. Editing the exception list never selects a coin automatically. Selecting a strategy stages the supported candidate watchlist; users may remove coins before saving.

All exceptions share the same position cap; no reserved or extra slots. Entry activation, pauses, daily protection, cooldowns, exchange/account readiness, fresh signal proof, pending operations and custom trading-window blocks still apply. The symbol-specific rule is checked during arbitration, admission, queued entry and immediately before submission. No historical signal replay when a window opens. No forced close when a strategy window ends; existing stops and source-owned exits continue all week. Optional user daily cutoff rules can still close positions.

## Defaults and editing

- CLOSED1h strength-qualified OB + CLOSED30m SMA50/200; no volatility entry gate.
- $50 market value per position; shared maximum 10; $0.50 gross initial stop.
- Fixed per-coin trailing: $1 gross activation, $0.10 giveback.
- Optional ATR Dynamic Action: choose in Trailing T/P; default completed1m Wilder14 ×2.5, editable.
- OB priority on agreeing entries; conflicting simultaneous directions skip; each position's source owns its close-only opposite signal exit.
- Account risk and leverage remain user-controlled. Defaults apply once server-side; saved edits persist. The UI stages profile defaults when choosing a strategy. Save strategy and trading symbols together before activation.
- Retain-open management is required when switching to/from combined profiles with protected positions. The original position's settings, source identity and verified stops remain attached; the new strategy governs new entries.

CAKE/ENA all-week permission is not a request to trade continuously, a guarantee of liquidity, or an instruction to bypass protection. A $1 trigger is not $1 guaranteed net profit.

## Evidence and release

See [research](review/hybrid72/RESEARCH.md), [results](review/hybrid72/research-summary.csv) and browser evidence in the same folder. Research uses previously reviewed data; forward simulation remains necessary. The running production server, credentials, data volume, Compose files and proxy routes are untouched. Review and deploy through the established exact-commit workflow; do not copy this work into a replacement repository.
