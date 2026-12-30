# PyZest

**Put some zests into your tests!**

PyZest is a Forge-CI fork of [Rustest](https://github.com/Apex-Engineers-Inc/rustest).
Version 0.1.0 is a launcher for the published Rustest 1.1.4 engine. It defaults to
one worker per invocation and skips speculative worker startup. It runs Python
tests using Rustest's pytest compatibility layer and pytest fallback.

Install in the Python 3.12+ environment that contains your project dependencies.

```sh
python -m pip install pyzest
pyzest tests/
pyzest -n 2 tests/
PYZEST_WORKERS=2 pyzest --collect-only tests/
```

An explicit worker count overrides PYZEST_WORKERS. Use a positive integer.
PyZest rejects automatic worker counts on the command line. The setting
controls the requested pool size. It cannot limit other invocations, project
plugins, nested processes or total RAM. Host-wide admission is future work.

The alternative Rust executable embeds the same Python launcher. Install
the engine and pytest in the active Python environment first.

```sh
python -m pip install rustest==1.1.4 pytest
soldr cargo install pyzest
pyzest tests/
```

Set PYZEST_PYTHON to the interpreter path for the Rust executable if needed.
Both packages provide the same command. Choose one installation method.
