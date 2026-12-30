"""Linux + GNU time. Run with the venv containing the checkout's release extension."""

import argparse
import filecmp
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def require_release() -> None:
    """Refuse a debug extension left by python/tests/helpers.py."""
    import rustest.rust as engine

    target = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target"))
    release = target / "release" / "lib_rust.so"
    installed = Path(engine.__file__).resolve()
    if (
        not installed.is_relative_to(ROOT)
        or not release.is_file()
        or not filecmp.cmp(installed, release, shallow=False)
    ):
        raise SystemExit("Release mismatch. Run soldr maturin develop --release --locked first.")


def generate(root: Path, case: str) -> list[str]:
    if case.startswith("duplicates"):
        count = 16000
        values = str([0] * count) if case == "duplicates-static" else f"[0]*{count}"
        (root / "test_dup.py").write_text(
            f'import pytest\n@pytest.mark.parametrize("x", {values})\n'
            "def test_x(x): assert x == 0\n"
        )
        return [f"test_dup.py::test_x[0_{i}]" for i in range(count)]
    files = [f"test_{i:03}.py" for i in range(100)]
    for name in files:
        (root / name).write_text("".join(f"def test_{j}(): pass\n" for j in range(50)))
    return [f"{name}::test_{j}" for name in files for j in range(50)]


def benchmark(
    case: str,
    samples: int,
    root: Path,
    *,
    preflight: str | None = None,
    metrics_dir: Path | None = None,
) -> None:
    expected = generate(root, case)
    env = dict(
        os.environ, PYTHONPATH=os.pathsep.join(map(str, (ROOT / "launcher/src", ROOT / "python")))
    )
    env["RUSTEST_COLLECT_TIER"] = "dynamic" if case == "dynamic" else "auto"
    env["RUSTEST_MANIFEST_CACHE"] = "off" if case in {"parse", "duplicates-static"} else "auto"
    collect = case not in {"run", "duplicates-run"}
    args = ["--collect-only"] if collect else ["--report-json", "report.json"]
    if metrics_dir is not None:
        # Keep the manifest and timing files outside the fingerprint watcher.
        args.extend(["-o", f"cache_dir={metrics_dir / 'runner-cache'}"])
    usage = (metrics_dir or root) / "usage"
    command = [
        "time",
        "-o",
        str(usage),
        "-f",
        "%U %S %M",
        sys.executable,
        *(
            ["-m", "pyzest"]
            if preflight is None
            else ["-c", preflight + "\nfrom pyzest import main\nraise SystemExit(main())"]
        ),
        "-n1",
        *args,
        ".",
    ]
    rows = []
    for i in range(samples + 1):
        if not collect:
            (root / "report.json").write_text("")
        start = perf_counter()
        proc = subprocess.run(command, env=env, cwd=root, capture_output=True, text=True)
        elapsed = perf_counter() - start
        if proc.returncode:
            raise RuntimeError(proc.stderr[-1000:] + proc.stdout[-1000:])
        if collect:
            ids = proc.stdout.splitlines()
        else:
            report = json.loads((root / "report.json").read_text())
            if report["exit_code"] or report["collection_errors"] or report.get("pytest_fallback"):
                raise ValueError(report["summary"])
            ids = [t["id"] for t in report["tests"] if t["status"] == "passed"]
            if len(report["tests"]) != len(expected):
                raise ValueError("unexpected result count")
        if ids != expected:
            raise ValueError(f"ordered IDs differ ({len(ids)} vs {len(expected)}): {ids[:2]}")
        user, system, rss = map(float, usage.read_text().split())
        if i:
            rows.append((elapsed, user + system, rss / 1024))
    print(
        case,
        "n",
        samples,
        "ids",
        len(expected),
        "median/p95 (wall s, CPU s, max RSS MiB)",
        [
            (round(median(c), 4), round(sorted(c)[math.ceil(samples * 0.95) - 1], 4))
            for c in zip(*rows)
        ],
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument(
        "cases",
        nargs="+",
        choices=[
            "duplicates",
            "duplicates-run",
            "duplicates-static",
            "dynamic",
            "run",
            "parse",
            "manifest",
        ],
    )
    options = parser.parse_args()
    if options.samples < 1:
        parser.error("samples must be positive")
    require_release()
    for case in options.cases:
        with TemporaryDirectory() as directory:
            benchmark(case, options.samples, Path(directory))
    require_release()
