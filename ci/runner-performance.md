# Measuring PyZest runner changes

[Issue #24](https://github.com/forge-ci/pyzest/issues/24) tracks the original
measurements. The CLI here imports the checkout's Rustest extension. A
published launcher with an upstream pin can behave differently.

## Build and test scheduling

Use Soldr for builds, lint, tests and Maturin, including pre-commit and Poe.
Sync with `--no-install-project` and run Poe with `uv run --no-sync poe` so
uv does not build the extension before Soldr starts. Leave Cargo jobs, the
compiler frontend, Rayon, Python CPU discovery and libtest at their defaults.
Use `soldr status` to check cache and adaptive capacity. Repeat a launcher
build in a fresh target directory to distinguish cache hits from Cargo
reusing local outputs.

On Linux for #77, Soldr 0.9.70 selected eight frontend jobs for the engine
and returned two cache hits and zero misses for a fresh launcher target.
These are observations on one host. Keep the pinned Dylint 6.6.0 compiler
crash workaround under Soldr's control. LLVM remains necessary for the
full-LTO extension (Forge #1844). The registry download and uv caches,
main-only cache saves and manifest experiments are separate controls.

Lint restores the Dylint nightly with its own component metadata. In
[queue run 52765634925](https://github.com/forge-ci/pyzest/actions/runs/52765634925),
restoring the base nightly over that cache left rustup trying to reinstall
`rustc-dev` over an existing `rustc-src/rust/Cargo.lock`. Use the solo
toolchain archive only outside lint. Keep the compiler cache in every job.

The native filters share no worker pool. The failed-spawn test uses a
nonexistent interpreter. The Windows heartbeat and interruption tests
use separate temporary trees, a private heartbeat and a per-run probe.
On Linux the same seven tests passed with automatic scheduling and with
eight test threads. Seven Windows cases were ignored on Linux. The full
engine suite passed 478 tests with automatic scheduling (eight ignored).
To investigate a timeout, run only the affected test with `-- --nocapture`.
Keep the two conformance gates in order because competing subprocesses
previously caused a timeout reported as a divergence (P1b.2 task 5 §10.7).
The single worker and CPU affinity below isolate benchmark measurements.

## Matched Linux runs

Use GNU time, Python 3.12, the same Soldr and Rust toolchains and a quiet
pair of CPUs inside a memory-limited scope. Adjust the CPU numbers to the
host. Build each revision separately. Copy the same benchmark scripts
into each checkout before measuring.

```sh
export SOLDR_CODEGEN_BACKEND=llvm
uv sync --frozen --all-extras --python 3.12 --no-install-project
uv run --no-sync soldr maturin develop --release --locked
systemd-run --user --scope -p MemoryMax=6G -p TasksMax=200 \
  taskset -c 30,31 .venv/bin/python ci/bench_runner.py --samples 5 \
  dynamic run duplicates duplicates-run duplicates-static
```

The Linux harness checks the imported extension against the release
library in the target directory before and after the run. The test helper
can reinstall a debug build. Rebuild after running the self-tests or use
an isolated checkout. Never mix profiles across samples.

Each workload uses a new directory, one warm-up, and a fresh CLI process
per observation. For a paired comparison, use `--samples 1` in both trees
and reverse their order each round. The script forces one worker in all
arms. Compare wall seconds with user + system CPU seconds. Peak RSS in
MiB is the largest process measured by GNU time. It excludes other
concurrent processes and any persistent daemon. The nearest-rank p95 is
just the maximum for fewer than 20 samples.

- `dynamic` collects 100 files of 50 plain functions with the dynamic
  collector. `run` executes those functions and parses the JSON report.
- `duplicates` collects one 16,000-case function whose values are
  constructed at import. `duplicates-run` also executes every case.
- `duplicates-static` supplies the same values as a literal list and
  disables manifest reuse to exercise Rust's ID allocator.
- `parse` and `manifest` collect the 100 ordinary files with static
  manifest reuse disabled and enabled respectively.

The harness checks ordered IDs, process status, and every execution
outcome. It rejects unexpected fallbacks. Never infer a general suite
speedup from the repeated-ID workload.

## Optional fingerprint experiment

Install zccache in a fresh directory outside the checkout. The daemon
client can start its matching daemon. Record its version separately and
run under the same limits as above.

```sh
target=$(safe-mktemp /tmp/pyzest-fingerprint)
uv pip install --python .venv/bin/python --target "$target" --only-binary :all: zccache==1.15.0
systemd-run --user --scope -p MemoryMax=6G -p TasksMax=200 \
  taskset -c 30,31 .venv/bin/python ci/bench_fingerprint.py "$target" --samples 15
```

The comparison uses identical CLI entry points and keeps the manifest
and GNU time output outside the watched tree. The three experimental
arms perform an extra check before normal collection. Each still has to
return all 5,000 IDs. In-process checks timed separately exclude imports
and show the cost of calling an already loaded fingerprint implementation.
The embedded arm uses the Rust-backed Python binding. A directly linked
Rust dependency would have a different startup cost.

In the release experiment, median warm collection took 121 ms. Direct
parsing took 119 ms and the added fingerprint checks raised end-to-end
time to 173–176 ms. The [1.15.0 daemon](https://github.com/forge-ci/zccache/blob/6f8ee7c2e15fdd56324841c636e1f323b2f9af81/crates/zccache-daemon-core/src/daemon/fingerprint.rs#L425)
checks known paths using size and modification time before rehashing.
Immediate queries missed an edit with a preserved timestamp and a newly
added file. Watcher timing can affect these results. Even a correct
content digest was identical for two different sets of IDs when an
environment variable changed. Keep collecting dynamic tests and running
their bodies on every request.

## Release measurements by milestone

These are median elapsed seconds on a Threadripper 3990X with the limits
above and Python 3.12.11. Each block had five samples after warm-up.
All revisions used the same harness with a release binary check.

| Revision | Collect 5k dynamically | Run 5k | Collect 16k static | Collect 16k dynamic | Run 16k |
|---|---:|---:|---:|---:|---:|
| 5c7df36 baseline | 0.783 | 1.292 | 0.687 | 7.939 | 10.517 |
| e408237 parameter IDs | 0.826 | 1.437 | 0.263 | 1.002 | 3.467 |
| c9ca35d signature reuse | 0.608 | 1.320 | 0.243 | 0.810 | 3.085 |
| 1e6497b capture | 0.592 | 1.123 | 0.250 | 0.833 | 2.472 |

The repeated-value case stresses ID generation. Ordinary tests improved
less, and their timings varied with host load. The first change alone
showed a slower 5k run in this sample. Check the CPU and memory figures
in [the issue](https://github.com/forge-ci/pyzest/issues/24) before
extrapolating to a different suite or worker count.
