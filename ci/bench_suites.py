"""Compare two Linux release checkouts in alternating order, one worker at a time.

Build each with SOLDR_CODEGEN_BACKEND=llvm soldr maturin develop --release --locked.
Example: .venv/bin/python ci/bench_suites.py ../before . collect select whole
Use --cold for fresh per-run directories. The first run per arm is excluded.
--legacy-collision explicitly expects the old false green only in the first arm.
"""

import argparse
import filecmp
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter


def check_release(tree: Path) -> None:
    (extension,) = (tree / "python/rustest").glob("rust.*so")
    if not filecmp.cmp(extension, tree / "target/release/lib_rust.so", shallow=False):
        raise ValueError(f"release extension mismatch in {tree}")


def prepare(root: Path, case: str) -> tuple[list[str], list[str]]:
    root.mkdir()
    if case in ("helpers", "modules"):
        body = (
            "".join(f"def func{j}(): return {j}\n" for j in range(100)) if case == "modules" else ""
        )
        for i in range(100):
            (root / f"h{i}.py").write_text(f"v={i}\n" + body)
        (root / "test_main.py").write_text(
            "".join(f"import h{i}\n" for i in range(100)) + "def test_it(): assert h49.v == 49\n"
        )
        return ["."], ["test_main.py::test_it"]
    if case == "collision":
        (root / "test_stack.py").write_text(
            """import pytest
@pytest.fixture(params=[1,2],ids=['a-b','a'])
def b(request): return request.param
@pytest.mark.parametrize('a',[1,2],ids=['c','b-c'])
def test_x(a,b): assert (a,b)!=(1,1)
"""
        )
        return ["test_stack.py"], [
            f"test_stack.py::test_x[{s}]" for s in ("a-b-c", "a-b-b-c", "a-c", "a-b-c")
        ]
    if case in ("select", "collect", "whole", "target"):
        names = [f"test_{i}" for i in range(4096)]
        (root / "test_s.py").write_text("".join(f"def {n}(): pass\n" for n in names))
        ids = [f"test_s.py::{n}" for n in names]
        if case == "target":
            return ids[:1], ids[:1]
        if case == "whole":
            return ["test_s.py"], ids
        return ids[::-1], ids[::-1]
    if case == "heavy":
        count, width = 30, 1
        body = (
            "xs=[\n" + "  (100,200,300,400),\n" * 1500 + "]\ndef test_0(): assert len(xs)==1500\n"
        )
    elif case == "files":
        count, width = 1500, 1
        body = "def test_0(): assert 1==1\n"
    else:
        count, width = 50, 50
        body = "import pytest\n@pytest.fixture\ndef number(): return 2\n" + "".join(
            f"def test_{i}(number): assert number==2\n" for i in range(width)
        )
    files = [f"test_{i:04}.py" for i in range(count)]
    for src in files:
        (root / src).write_text(body)
    return ["."], [f"{src}::test_{i}" for src in files for i in range(width)]


def measure(
    tree: Path, root: Path, case: str, args: list[str], ids: list[str], legacy: bool
) -> tuple[float, float, float]:
    env = dict(
        os.environ, PYTHONPATH=os.pathsep.join(map(str, (tree / "launcher/src", tree / "python")))
    )
    report = root / "result.json"
    report.write_text("")
    flags = ["--collect-only"] if case == "collect" else ["--report-json", str(report)]
    cmd = [
        "time",
        "-o",
        "usage",
        "-f",
        "%U %S %M",
        sys.executable,
        "-m",
        "pyzest",
        "-n1",
        *flags,
        *args,
    ]
    start = perf_counter()
    proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=90)
    elapsed = perf_counter() - start
    fails = case == "collision" and not legacy
    if proc.returncode != int(fails):
        raise ValueError((proc.returncode, proc.stderr[-500:], proc.stdout[-500:]))
    if case == "collect":
        if proc.stdout.splitlines() != ids:
            raise ValueError("ordered selection mismatch")
    else:
        result = json.loads(report.read_text())
        expected = [
            (name, "failed" if i == 0 and fails else "passed") for i, name in enumerate(ids)
        ]
        actual = [(t["id"], t["status"]) for t in result["tests"]]
        if (
            result["exit_code"] != proc.returncode
            or result["collection_errors"]
            or actual != expected
        ):
            raise ValueError((result["summary"], actual[:5]))
        if case != "collision" and result.get("pytest_fallback"):
            raise ValueError("unexpected fallback")
    user, system, rss = map(float, (root / "usage").read_text().splitlines()[-1].split())
    return elapsed, user + system, rss / 1024


def compare(trees: list[Path], case: str, samples: int, cold: bool, legacy: bool) -> None:
    rows: list[list[tuple[float, float, float]]] = [[], []]
    suites: dict[Path, tuple[list[str], list[str]]] = {}
    with TemporaryDirectory() as d:
        for i in range(samples + 1):
            for arm in [0, 1] if i % 2 == 0 else [1, 0]:
                root = Path(d) / f"arm_{arm}_{i if cold else 0}"
                if root not in suites:
                    suites[root] = prepare(root, case)
                args, ids = suites[root]
                row = measure(trees[arm], root, case, args, ids, legacy and arm == 0)
                if i:
                    rows[arm].append(row)
    for arm, data in enumerate(rows):
        print(
            case,
            "cold" if cold else "warm",
            trees[arm],
            samples,
            "median/p95 wall s, CPU s, peak MiB",
            [
                (round(median(col), 4), round(sorted(col)[math.ceil(0.95 * samples) - 1], 4))
                for col in zip(*data)
            ],
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trees", nargs=2, type=Path)
    parser.add_argument(
        "cases",
        nargs="+",
        choices=[
            "heavy",
            "modules",
            "helpers",
            "collision",
            "collect",
            "select",
            "whole",
            "target",
            "files",
            "assertions",
        ],
    )
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument(
        "--cold", action="store_true", help="use fresh suite directories on every run"
    )
    parser.add_argument(
        "--legacy-collision",
        action="store_true",
        help="require the known incorrect four passes on the first tree only",
    )
    opts = parser.parse_args()
    if opts.samples < 1:
        parser.error("positive sample count required")
    roots = [tree.resolve(strict=True) for tree in opts.trees]
    for tree in roots:
        check_release(tree)
    for case in opts.cases:
        compare(roots, case, opts.samples, opts.cold, opts.legacy_collision)
    for tree in roots:
        check_release(tree)
