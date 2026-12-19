# Manual daily allowance reset

Daily Protection offers **Reset daily allowance**, followed by a preview and confirmation. No typed phrase is required. Preview shows verified account equity, saved daily-loss percentage and resulting new allowance. Confirmation expires after 30 seconds; changes to the account, relevant risk state, settings or UTC day require a new preview.

The server requires paused entries, connected account management, no open positions (including positions outside THOTH), no owned positions awaiting reconciliation, no unfinished journal entries, outstanding account orders or queued entry/exit work. Other account protection locks must be resolved first. Exchange reads must succeed; the reset sends no exchange order requests.

The reset starts a new daily baseline and peak from current equity, clears the daily loss used/lock and records an audit event. It preserves trade history, transfer accounting, independent protection state and cooldowns. Entries remain paused; automatic resume intent is cleared. Confirming a reset grants a fresh loss budget and can therefore allow additional losses later that day.

The existing automatic **00:00 UTC** daily rollover remains unchanged. If monitoring misses midnight, the existing explicit-baseline requirement still applies; this feature does not fabricate a midnight equity value. Account reads cannot provide an atomic venue-wide lock against another trading client; use the existing dedicated-account requirement.

Deployment must preserve the existing Compose files, data volume and credential mounts. Pause entries, back up stopped application state and verify recovery before resuming. Lab and customer Review need this feature in their own reviewed builds; preparing this original-repository change does not install it on any server.
