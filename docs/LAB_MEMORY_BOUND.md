# Lab memory bounds and restart diagnosis

The operator reported 29 Lab restarts. Kernel memory-cgroup kill logs named container bcc968b31d53, matching the inspected Lab hostname. Its configured memory limit is 384 MiB. The saved account has 293 selected coins and strategy sr_sma_7_50. Its current paused-entry status does not disable market observation: the feed intentionally continues baselining selected symbols while account management is connected, preventing replay of signals from a pause.

Two retention paths are bounded by this update:

- Public candle caching previously used a five-second time bucket as part of the key, retaining multiple expired generations in a 256-entry LRU. It now replaces data per request key, evicts expired data, caps retained candles at 32,000 and caps entries at 64. Concurrent callers for the same key share one refresh. Failed refreshes do not serve expired data. Freshness remains five seconds; public feeds remain the source. Instrument metadata has a separate bounded 300-second cache.
- Basic-strategy downloads previously kept all completed futures and all candle packets in RAM until batch analysis. Lab now holds at most four downloads in flight and temporarily spools public candle packets to disk in its own volume. It still collects the batch and processes symbols in their configured order, using the original strategy, risk, exit and protection code. Temporary packets are removed on normal completion, errors and cooperative worker stop. An abrupt process kill can leave a temporary scan directory; these contain only replaceable public candles, not account state.

The spool is opt-in through Lab's feed adapters, including retained-position adapters. The default native runner behavior remains available for other deployments. No symbols are removed and no observations, charts, Fed fetching or opt-in push features are disabled. The 384 MiB limit, saved settings, balances, positions, history, password and site address are preserved.

## Validation

All 935 repository tests passed. New tests cover cache freshness/failure behavior, total-bar and entry bounds, concurrent refreshes, packet round-trips and cleanup, and a 293-symbol comparison of batch observation output/order against the original in-memory path, including an unavailable-symbol case. Existing protection and retained-position recovery suites passed.

Reproducible fixture allocation tests measured peak RSS of 131.12 MiB before versus 26.18 MiB after for the cache case, and 219.00 MiB versus 31.38 MiB for a 293-symbol cache-plus-download batch. These are isolated allocation comparisons, not complete application measurements.

A full native Lab test selected 293 coins with sr_sma_7_50, enabled account management while leaving entries paused, ran background processing and made three chart reads. Over 143.81 seconds it observed all 293 symbols, started three scans and peaked at 124.23 MiB RSS. The test used generated public-data/Fed fixtures, not a production feed. Managed Cloud cgroup enforcement was not established; a short fixture test does not guarantee every real-data workload or long-running process stays below 384 MiB. Inspect memory and restart counts on the server after deployment. See docs/review/lab/memory-checks.json and tools/check_lab_memory_soak.py.

The offline Lab image build/import smoke check uses no network, real credentials or real execution. No production service was changed by these validations.

## Installation and verification

Use the existing Lab checkout, project, volume, password and proxy route. Fetch and pin the reviewed commit, preserve the current image, update the image tag with prepare_lab.py, and build only Lab. Pause Lab entries, stop only Lab, and verify a backup of the stopped volume before starting its new image. Recheck health, all selected symbols/settings, paused entries and account recovery.

Record the new container's restart count and memory usage after startup and again under the actual workload. Container replacement resets its restart counter, so compare subsequent samples from the same container. One sign-in after the deliberate restart is expected; session expiry and security-change revocation remain unchanged. Live biometric sign-out is a separate investigation because Live did not show restarts.
