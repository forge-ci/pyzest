"""Alternate two installed CLI paths in an isolated temporary project."""

import math
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def measure(command: Path, selectors: list[str], root: Path, count: int) -> float:
    start = time.perf_counter()
    result = subprocess.run(
        [command, *selectors], cwd=root, capture_output=True, check=True, timeout=30
    )
    elapsed = time.perf_counter() - start
    if f"{count} passed".encode() not in result.stdout + result.stderr:
        raise RuntimeError(result)
    return elapsed * 1000


def compare(before: Path, after: Path, samples: int = 30) -> None:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        file = root / "test_small.py"
        file.write_text("".join(f"def test_{i}(): assert {i} == {i}\n" for i in range(5)))
        for count in (1, 3, 5):
            selectors = [f"{file.name}::test_{i}" for i in range(count)]
            if count == 5:
                selectors = [file.name]
            baseline: list[float] = []
            candidate: list[float] = []
            runs = [(before, baseline), (after, candidate)]
            for index in range(samples + 1):
                for command, group in runs:
                    elapsed = measure(command, selectors, root, count)
                    if index:
                        group.append(elapsed)
                runs.reverse()
            for command, values in ((before, baseline), (after, candidate)):
                median = statistics.median(values)
                p95 = sorted(values)[math.ceil(samples * 0.95) - 1]
                print(f"{count} tests {command}: median {median:.2f} ms p95 {p95:.2f} ms")


if __name__ == "__main__":
    compare(Path(sys.argv[1]).absolute(), Path(sys.argv[2]).absolute())
