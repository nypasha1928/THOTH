# Slate pages and organized strategies

The trading desk uses the supplied screenshot as a color reference: slate-blue surroundings, charcoal surfaces, pale-blue headings and blue navigation buttons. Chart, Positions, History, Analysis, Trailing Comparison, Alerts, Settings and Security each have a distinct page tint. Gains, losses, warnings, volatility dials and saved chart appearance retain their meanings.

Navigation retains native bookmarkable hash links. Selected buttons have a bright fill and underline, clicks have a short confirmation state, keyboard focus has a visible outline, and reduced-motion preferences are respected. Mobile navigation uses two rows of four touch targets. Navigating cannot save trading settings or submit orders.

The strategy chooser is organized into:

1. Combined Strategies, including the 72h + CAKE/ENA all-week profile.
2. Order Block · 1h.
3. Trend & Pullback · 30m.
4. Swing Strategies · 4h / Daily.
5. Support / Resistance.
6. Moving Average Crosses.

Fourteen minute-based legacy execution profiles are removed from new selection. The complete catalogue is recorded in [strategy-catalog.json](review/hybrid72/strategy-catalog.json). A currently saved retired profile appears as a disabled **Current only** choice so its settings can still be read and edited without silently changing strategies. Its engine, journal recovery, history and original position management remain supported. Changing away removes it from future selection. Existing saved 1m setup clocks remain readable but cannot be chosen as a new setup clock. The 1m chart view and optional 1m ATR calculation remain available.

History/analysis filters keep older profiles and receive labels for the new combined strategy. Page colors and chooser organization are presentation changes; backend strategy logic, stops, execution protections and saved customer data are not migrated.

Review screenshots and browser evidence: [slate-pages](review/slate-pages). Production has not been deployed by preparing this branch.
