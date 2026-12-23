# THOTH Lab — original native app, public feeds with isolated simulated execution

THOTH Lab is a separate deployment from the **original `nypasha1928/THOTH` repository**. It uses the original native interface, 34 grouped strategy choices plus current-only legacy compatibility, account supervisor, execution journal, risk controls, retained-position management, and scoped position controls. It does not import the THOTH-customer project, its Studio shell, catalogue, or IFVG additions.

The Lab branch is based on reviewed original commit `8e4b863451d131132437ab038980cb3d2b04f84b`, including the pending login concurrency and trailing-meter fixes. The normal `thoth.app:app` entry point remains available; the manual daily allowance reset is a shared native feature. Lab opts into a separate `thoth.lab:app` entry point.

## Recent THOTH parity update

The Lab parity branch also includes the original THOTH update at `784eb4d6b355ad188fb77c676ccac142e65f994f`: combined strategies and retained source ownership, editable presets, optional ATR Dynamic Action, the72h schedule with selected CAKE/ENA all-week exceptions, grouped strategy choices, page palettes and navigation feedback. Lab retains its simulated transport, no-account-acknowledgment start button, public market feeds, Fed calendar, opt-in phone push and bounded candle caching/packet spooling. Existing Lab balances, settings, positions and history stay in the same Lab volume. See [parity release notes](LAB_THOTH_PARITY.md).

## What is simulated

Lab replaces only I/O and presentation at bootstrap: a local simulated account/order protocol, original public candles/marks and volatility observations, and explicit simulation labels. The exchange adapter is adapted from the previously tested synthetic I/O implementation at THOTH-customer commit `057c223`; it is copied into this repository and has no customer-repository runtime dependency. Strategy calculations and native execution/risk decisions are not reimplemented in that adapter.

The simulator is development infrastructure: fills/protective exits occur at sampled public marks and omit fees, funding, exchange latency/depth, slippage and liquidation. It is not evidence of live execution fidelity or profitability. No historical live account is copied. A new Lab starts with a synthetic balance of 250 USDT.

The original compatibility API paths/identifiers, including `/api/live`, remain for native JavaScript compatibility. They do not grant real execution in Lab. Health and snapshots explicitly report simulated execution, real orders disabled and payments disabled. Readiness reports simulation readiness separately and never claims live-ready.

## Isolation

- Planned URL: `https://lab.thothtrade.com`.
- Native entry point: `thoth.lab:app`; normal live entry point is not replaced.
- Separate checkout/worktree: `/opt/thoth-lab`, branch `codex/thoth-lab`, pinned at the reviewed exact commit.
- Separate Compose project: `thoth-lab`, service `lab`, dedicated image and Dockerfile (`deploy/lab/Dockerfile`).
- Separate volume: `thoth-lab_lab-paper` mounted only at `/app/lab-data`. Do not mount original live data or the customer review volume.
- Separate password: `/etc/thoth-lab/password`, UID/GID 10001, mode 0400. No production or customer password/key mounts.
- Dedicated Docker bridge network `thoth-lab-edge`, upstream alias `thoth-lab:8080`. Lab publishes **no host port**. Only the existing HTTPS proxy is additionally connected to this network. Outbound access is required for public data, Fed-calendar fetching and opt-in Web Push.
- Requested resource caps: 384 MiB, 0.4 CPU core, 128 PIDs. Check effective limits and available server memory before installation. The existing server reported 783 MiB available before Lab; that is an observation, not an assurance of future headroom.
- Bootstrap rejects real execution flags, any Bybit credential configuration, native production password/data/hostname variables, protected existing paths, and an unrecognized nonempty data directory. It requires its own strong Lab password and hostname.
- The local account/order transport has no real trading implementation. Lab guards the original SDK transport so only non-private GET requests under `/v5/market/` are allowed. Private account and order calls through that transport fail before network access.
- Original Fed-calendar fetching and opt-in external Web Push are enabled. Notifications identify Lab and simulated trading. Actual delivery depends on server connectivity and browser/device permission; local verification mocks delivery.

## Operator installation

Use one reviewed command at a time; these notes are not a bulk deployment script.

1. Add Cloudflare **A** record `lab` → `165.227.169.71`, **DNS only**, TTL Auto. Preserve the existing `app` and `review` records. Check DNS resolves correctly.
2. Check original and customer review health and host memory. Do not start a third service during an incident or low-memory condition. Resource caps do not eliminate shared-host contention; use a separate host for heavy stress testing.
3. Fetch `origin/codex/thoth-lab` in the existing original THOTH repository, then create a detached Git worktree at the exact reviewed commit in `/opt/thoth-lab`. Fetch/worktree creation leaves `/opt/thoth`'s current revision and its local Caddy configuration changes intact. Do not check out Lab over the running live checkout. Git read access must include the original THOTH repository, not just THOTH-customer.
4. In the Lab worktree, run `python3 tools/prepare_lab.py --host lab.thothtrade.com` as server root. Choose a **new Lab-only password** at the hidden prompts. It creates only the dedicated secret and ignored `.lab.env`, records the image tag from the current commit, preserves valid existing secrets, and refuses live/customer checkout paths. Share the password privately, never in the support chat.
5. Validate `docker compose --env-file .lab.env -p thoth-lab -f compose.lab.yaml config --quiet`, then build only `lab`, and start only `lab` with `up -d --no-build --wait --wait-timeout 180 lab`. Builds also use resources; monitor the existing services.
6. Check health from **inside the Lab container** using `docker exec thoth-lab-lab-1 python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/healthz').read().decode())"`. Confirm application THOTH Lab, execution simulated-only, real_orders_enabled false, payments_enabled false. Inspect actual cgroup memory.max/cpu.max (expected 402653184 and a 0.4-core quota) and only the Lab mounts/network. Do not expect host port 8121 or any other published Lab port.
7. Attach only `thoth-proxy-1` to `thoth-lab-edge` if not already connected. Preserve its existing `thoth_internal` and `thoth-customer-review-edge` connections. A future proxy container recreation needs these extra manual attachments restored; the original production Compose files are not changed.
8. Back up the **current** `/opt/thoth/deploy/Caddyfile`, including the customer review block. Append only `deploy/lab/Caddyfile.snippet` to a new candidate. Refuse duplicates/conflicting Lab host blocks. Validate via the existing proxy: `docker exec -i thoth-proxy-1 caddy validate --config /dev/stdin --adapter caddyfile < CANDIDATE`.
9. After validation and checking source/candidate/backup hashes, write the candidate **in place** into the bound existing Caddyfile, then gracefully reload Caddy. Do not replace its inode, restart original containers, or use an older pre-review backup. On failure restore the exact current backup in place and reload it; that preserves both app and review routes.
10. Verify public browser-trusted HTTPS, login, native interface, strategy selection/settings persistence, and simulated activation/pause. Recheck `app.thothtrade.com` and `review.thothtrade.com` health. Do not change live entries as part of this installation.

Caddy obtains the public certificate automatically. The internal certificate and certificate-ignore settings used in local tests are not for public deployment.

## Tester workflow

Colleagues use the Lab URL and Lab-only password in a browser. They can choose strategies, change supported settings, save, and enable/pause simulated entries through the native interface. The persisted simulated balance is visible before activation. Simulated-account acknowledgment is automatic, its checkbox is hidden, and Enable simulated entries starts directly without an account-verification dialog. Site sign-in is unchanged. Strategy settings should be changed with new entries paused. Existing protected positions can retain original exit rules when the native keep-open option and checks permit it.

There is one shared Lab account/settings/history. Changes affect all testers. This is not independent customer accounts or tenant isolation. Native charts and strategy inputs use original public feeds; fills and balances are simulated locally. A public feed failure does not fall back to synthetic prices. A qualifying formation may take time; enabling entries does not promise immediate fills. No public force-order/debug endpoint is added.

Daily Protection includes a manual **Reset daily allowance** preview/confirmation. It requires all positions closed, entries paused and pending operations settled; the automatic 00:00 UTC rollover remains. A manual reset grants a fresh budget from current equity and leaves entries paused. See [reset semantics](DAILY_ALLOWANCE_RESET.md).

## Updates and rollback

Update through Git and exact reviewed commits in the same Lab worktree; do not make replacement ZIP copies or edit deployed source directly. Pause Lab entries, stop **only Lab**, back up its stopped volume and matching private credential/config state, preserve the old image tag, and rebuild/start only Lab. Verify settings, owned position protection and paused entries after restart before testing again. Session cookies expire on process restart as before.

Do not roll back to binaries without retained-position support while such simulated positions exist unless a compatibility migration is reviewed. Never copy a Lab backup into the live or customer review volume. Keep the deliberate local Caddy configuration changes when updating the original checkout.

To stop Lab and keep test history: `docker compose --env-file .lab.env -p thoth-lab -f compose.lab.yaml stop lab`. Do not remove any live/review volume. Remove the Lab route through backup/candidate validation/graceful reload when retiring the site.
