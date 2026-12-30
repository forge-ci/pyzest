# PyZest

**Put some zests into your tests!**

PyZest is a Forge-CI fork of [Rustest](https://github.com/Apex-Engineers-Inc/rustest).
Version 0.2.1 bundles the optimized PyZest engine. It defaults to
automatic worker selection and skips speculative worker startup. It runs Python
tests using Rustest's pytest compatibility layer and pytest fallback.

Install in the Python 3.12+ environment that contains your project dependencies.

```sh
python -m pip install pyzest
pyzest tests/
pyzest -n 2 tests/
PYZEST_WORKERS=1 pyzest --collect-only tests/
```

Running `pyzest` is equivalent to `pyzest -n auto` unless `PYZEST_WORKERS`
is set. A command-line count takes precedence. Use a positive integer,
`auto` or its Rustest alias `logical`. Automatic sizing uses available logical
CPUs at launch, respecting Linux CPU affinity and standard cgroup v2 CPU
quotas (rounded down, minimum one).

Each invocation sizes its own pool. Concurrent runs can oversubscribe the
machine. This release has no shared admission service or memory limit.
For many agents, set a per-job budget such as `PYZEST_WORKERS=2` until
a host scheduler is available.

The alternative Rust executable embeds the same Python launcher. Install
the engine and pytest in the active Python environment first.

```sh
python -m pip install pyzest
soldr cargo build --release --locked -p pyzest
pyzest tests/
```

Set PYZEST_PYTHON to the interpreter path for the Rust executable if needed.
Both packages provide the same command. Choose one installation method.

### Small standalone runs

For a plain test file in the current directory, the CLI can run up to eight
selected synchronous tests in its fresh interpreter. It reads the file every
time, parses it once and compiles the checked syntax tree. No successful
outcome or user interpreter is reused. The short path accepts only simple
self-contained test functions. Imports, fixtures, lifecycle hooks, project
configuration, pytest plugins and explicit flags use the regular engine.
Use `-n auto` explicitly to request the full runner and its detailed reporting.
Small runs print a summary and Python tracebacks on failure.

Compare two installed commands with
`python ci/bench_small.py /path/to/baseline/pyzest /path/to/new/pyzest`.
The benchmark covers trivial tests and measures CLI overhead.
