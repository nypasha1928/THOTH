# THOTH Lab verification

Original native application based on `8e4b863`; no customer UI or repository dependency. Local verification does not mean the public site is installed.

The public-feed revision passed **919 repository checks**, including six focused Lab tests. The shared daily-reset revision passed **921 original repository checks**, including eight reset/API tests; the final Lab-focused run and desktop/mobile browser flow also cover the integrated reset. They cover execution/credential/config rejection, auth and assets, public-feed failure without synthetic fallback, blocked real private/order transport, protected simulated fills, scoped closes, history and restart recovery. Fed parsing uses fixture responses and opt-in phone push uses a mocked sender; actual external delivery remains unverified.

Four setup-helper tests in disposable root containers verified secret UID 10001, mode 0400, idempotency, symlink rejection and protected checkout paths. The dedicated image built. Desktop and 390-pixel mobile Chromium checked the original native interface, 43 profiles, editable defaults/save/reload, button-only activation/pause, secure session cookie, second-browser shared settings and logout. Adjacent artifacts use a clearly labelled fixture harness, not real market observations.

The dedicated bridge allows original public Bybit/Fed/push traffic. Lab has no published host port or real credentials; real orders are unavailable. Managed Cloud cgroups do not prove actual server resource enforcement. Public DNS, trusted TLS, actual upstream connectivity, push delivery and host headroom remain installation checks.

Simulated fills omit fees, funding, exchange latency/depth, slippage and liquidation. Representative execution is tested; exhaustive candle-to-fill coverage and profitability are not claimed. No production credentials, live account, customer Review data or real payments were used.

The manual Daily Protection reset requires all positions closed, entries paused and all orders settled. Confirmation previews the new allowance; no phrase is typed. Local browser verification confirmed that entries remain paused after reset. Automatic UTC rollover is covered by the shared reset suite.

GUI continuation: seven Lab tests cover automatic simulated acknowledgment and visible initial balance without enabling entries. Desktop/mobile browser checks cover direct activation, full-label coin selection without navigation, confirmed saved/dirty button states and rejected-save retry. Shared native account acknowledgment remains enforced. Test market/Fed inputs are fixtures, not a live-data validation.
