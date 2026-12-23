# Mixed schedule research: 72 hours plus CAKE/ENA all week

Same shared maximum of 10 positions, $50 notional each, $0.50 gross initial stop. Combined CLOSED1h OB strength and CLOSED30m SMA50/200, frozen 50-coin strengths. Entry-hour exceptions only; no extra slots.

| Period | Method | 72h net | Mixed net | 72h drawdown | Mixed drawdown | Higher-cost mixed net |
|---|---|---:|---:|---:|---:|---:|
| full | fixed1 | 139.91 | 147.74 | 16.75 | 16.75 | 83.40 |
| full | atr1 | 137.74 | 150.61 | 17.22 | 17.22 | 80.61 |
| full | fixed2 | 173.09 | 175.20 | 20.65 | 23.29 | 134.93 |
| later | fixed1 | 83.69 | 93.84 | 16.75 | 16.75 | 61.97 |
| later | atr1 | 86.04 | 100.79 | 17.22 | 17.22 | 68.63 |
| later | fixed2 | 120.43 | 131.40 | 20.65 | 23.29 | 112.03 |

Full: October 20, 2026 00:00 UTC–December 9 00:00 UTC. Later: November 10 09:00 UTC–December 9 00:00 UTC. Periods overlap and have already been reviewed; this is exploratory, not unseen validation.

Normal costs: fees 5.5bp/side + slippage 2bp/side; higher 7.5bp + 5bp. Primary trailing evaluated at minute close with next tradable open fills; hard stop checked intrabar first. ATR uses completed 1m Wilder14 ×2.5. Fixed1/fixed2 use $1/$2 activation and $0.10 giveback. No early breakeven. Net includes terminal open-position valuation. Drawdown sampled at minute closes. Funding, liquidation, exchange tick/lot/minimum constraints, depth, real latency and daily allowance locks excluded.

All 12 mixed portfolio cases passed shared cap and symbol-hour eligibility assertions. Runtime/research schedule parity independently checked across every minute of winter/summer weeks. Backend functional fixtures use only a private fake exchange. Real trading execution differs from historical minute-data approximations.

Default fixed1 selected for this profile to match the requested $1 activation. Fixed2 historical profit is a comparison, not a guarantee or automatic override. Existing positions retain original protections and entry-source exits.
