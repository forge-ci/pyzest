# PyZest defaults policy

**A stock install and a bare `pyzest` command must take the fastest proven
path that runs the requested suite correctly within the available budget.**
Users should only need switches for exceptions. Apply this to the Python and
Rust launchers, release builds, engine changes and every upstream update.

## How to choose a default

1. **Turn on verified speedups automatically.** Detect when they apply.
   Provide a narrow way to turn them off for diagnosis or incompatible
   suites. Do not hide the best supported path behind a performance preset,
   optional dependency or custom build.
2. **Preserve the test contract.** A faster run must account for the same
   selected test IDs, including duplicates, setup, call, teardown, skips,
   expected failures and exit status. Honor project configuration and plugins.
   If a fast path cannot prove eligibility, use the compatible path and say
   why. If neither path can honor the request, fail clearly. Missing reports,
   worker death and incomplete collection must never produce success.
3. **Make extra work and semantic changes opt-in.** Require an explicit
   request from the CLI or project configuration to narrow the suite,
   execute additional code, relax isolation, repeat side effects or change
   the meaning of failure. Preserve those requests even if they cost time.
4. **Optimize throughput on a shared host.** Treat automatic concurrency as
   a ceiling. Use less for small suites and expensive fixtures when evidence
   supports it. Charge startup, imports, helpers and fallback processes to the
   same budget. Under memory pressure, delay new admissions so older work can
   finish. Keep reservations until descendants exit.

## Audit of the shipped launchers

PyZest 0.2.0 ships the optimized fork as a native wheel. The [Python entry point](launcher/src/pyzest/__init__.py)
also supplies the [Rust executable](launcher/src/main.rs). The Python package
bundles the engine. The Rust executable uses the wheel in the selected Python environment.

| Area | Stock behavior and policy decision | Exception |
|---|---|---|
| Workers | Keep automatic sizing. Unlike upstream's default of up to four, PyZest resolves available logical CPUs, affinity and visible Linux cgroup v2 quotas before calling Rustest. | CLI count wins over `PYZEST_WORKERS`, then `auto`. Use `-n 1` for serial execution. |
| Discovery | Keep static collection for eligible `--collect-only` inputs with dynamic handling for uncertain files. An execution run still imports test modules. | Use `RUSTEST_COLLECT_TIER=dynamic` to check collection. |
| Execution | Keep native execution, module batches, buffered results and reuse of a worker's imports within a run. Preserve pytest fallback for unsupported suites. | `--no-pytest-fallback` is an explicit compatibility risk. Never enable it to improve benchmark numbers. |
| Caching | Keep validated bytecode reuse and scheduling history. Retain the static manifest cache provisionally. Never infer a passing test from a manifest hit. | `RUSTEST_MANIFEST_CACHE=off` bypasses only the manifest. Compare clean and warm runs before changing it. |
| Failures | Keep assertion rewriting, captured output and a complete run. Preserve diagnostics even on the fastest path. | `-s` disables capture. `-x`, `--maxfail`, `--lf` and `--ff` explicitly change completion, selection or order. |
| Extras | Keep coverage, watch mode, Markdown execution, structured reports and verbose output opt-in. | `--cov`, `--watch`, `--codeblocks`, `--report-json PATH`, `--llm`, `-v`. |
| Async | Keep sequential execution within an event loop by default. | Overlap requires both a concurrency setting and tests marked `concurrent`. |
| Isolation | Keep fresh sessions across invocations. Do not silently reuse live interpreters, retry failures, quarantine tests or skip allegedly unaffected cases. | Any future mode changing these semantics must be explicit and report what changed. |

## Differences to resolve before promoting more fast paths

* **Splitting files.** PyZest passes an explicit worker count even for bare
  runs. This enables [upstream slicing](src/engine/collect.rs) and can repeat
  module or class setup. Default to whole files where safe splitting cannot
  be established. Require opt-in for splits that can repeat scoped setup.
  **Current gap:** no separate split switch exists. Use `-n 1` for sensitive
  suites today. On a cold two-CPU run, a 40 KB module with 20 parametrized
  cases plus a second small file produced two module setups versus one
  serially. Both passed 21 cases. Check fixture counts as well as results.
* **Prestarting workers.** The launcher bypasses [upstream speculative startup](python/rustest/__main__.py).
  Keep it off until starts can be admitted and paced before imports. In a
  warm two-worker comparison on eight tiny files, prestart reduced median
  time from 205.8 ms to 196.6 ms over seven runs per variant. That narrow
  gain does not justify a startup burst across agents. Promote bounded
  prestart automatically once shared-load tests support it.
* **Manifest cache.** [Upstream measurements](src/engine/manifest_cache.rs)
  found slower warm reads than parsing. Our alternating 500-file,
  5,000-function collection probe measured 101.1 ms on versus 102.1 ms off
  over nine warm runs per mode, with identical IDs. Treat this as a tie.
  Retest on real trees before making persistence opt-in. Both probes used
  CPython 3.13.16 on two allowed CPUs with a 1 GiB scope limit.
  The [fingerprint experiment](ci/runner-performance.md) found extra work
  on the synchronous path. Keep zccache optional for benchmarking. A source
  fingerprint cannot certify dynamic IDs or a successful run.
* **Build profile.** The upstream [engine release profile](Cargo.toml)
  favors size with `opt-level = "s"`. The [launcher crate](launcher/Cargo.toml)
  builds separately. Compare engine levels 3 and s on installed wheels before
  changing the engine profile. Prefer measured end-to-end speed over binary
  size unless distribution constraints justify an exception.
* **Host limits.** Current sizing is per invocation. Shared leases, gradual
  ramp-up and RAM admission remain future work.
  Concurrent agents can still oversubscribe the machine. Budget each job
  explicitly on shared hosts until coordination exists.

## Review requirements

For any new switch, changed default or upstream bump, record the stock
behavior, reason, opt-out or opt-in, and supporting tests in the PR. Update
this table and [launcher checks](launcher/check.py) when behavior changes.

- Test the installed commands with no overrides first. Check explicit
  exceptions separately. Exercise passing, failing, empty and broken suites.
  Compare IDs and phase outcomes against project-pinned pytest or unittest.
  Include a failing test that a proposed shortcut might miss.
- For speed claims, compare stock release artifacts on the same interpreter,
  inputs and dependencies. Include targeted reruns, discovery and full runs
  on synthetic and real suites. Separate cold and warm results. Repeat with
  matched **actual** worker counts and CPU headroom. For scheduling changes,
  also run competing clients inside a bounded scope.
- Report sample size, elapsed milliseconds, CPU-seconds, whole-job peak MiB,
  throttling and pressure. Record fallback and fixture counts. Prefer the
  simpler behavior when evidence is inconclusive. A false green blocks
  promotion regardless of speed.

See the [matched CPU and memory measurements](https://github.com/forge-ci/ci.yml/issues/802#issuecomment-8210669627)
and [execution profiles](https://github.com/forge-ci/ci.yml/issues/802#issuecomment-8210906865).

## Platform and validation defaults

Keep resource policy in portable callers. Read native limits in
`launcher/src/pyzest/platforms/` and put process ownership and path
semantics behind the Rust platform facade described in AGENTS.md.
Worker admission continues to use the caller's current environment.
Do not infer resource availability from a cached build or lint result.

A full lint proof covers all declared platforms. When proof is absent,
out of date, sampled for audit or ineligible, the merge queue runs lint. Run
the installed launcher tests locally and on the Linux merge queue. A pull request
verifies proof only. Releases also require the full corpus and native wheel checks. Judge changes in CI latency separately
from the elapsed time of user test suites.
