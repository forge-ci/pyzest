"""Optional zccache experiment. Never skip collection or execution on a cache hit."""

import argparse
import importlib
import os
from pathlib import Path
import subprocess
import sys
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from bench_runner import ROOT, benchmark, require_release


def controls(root: Path) -> None:
    fp = importlib.import_module("zccache.fingerprint")
    native = importlib.import_module("zccache.fingerprint._native")
    file = root / "test_a.py"
    file.write_text("def test_a(): pass\n")
    stamp = file.stat().st_mtime_ns
    caches = [fp.FingerprintCache(root / mode, cache_type=mode) for mode in ("two-layer", "hash")]
    for cache in caches:
        if not cache.check(root=root, ext=["py"]).should_run:
            raise ValueError("fresh cache incorrectly hit")
        cache.mark_success()
        if cache.check(root=root, ext=["py"]).should_run:
            raise ValueError("no warm cache hit")
    digest = native.hash_files(str(root), ["py"])
    file.write_text("def test_b(): pass\n")
    os.utime(file, ns=(stamp, stamp))
    for cache in caches:
        print(
            cache.cache_type,
            "same-size restored-time edit detected:",
            cache.check(root=root, ext=["py"]).should_run,
        )
    if digest == native.hash_files(str(root), ["py"]):
        raise ValueError("embedded hash missed edit")

    # An immediate query can precede watcher delivery.
    (root / "test_added.py").write_text("def test_added(): pass\n")
    for cache in caches:
        if not cache.check(root=root, ext=["py"]).should_run:
            print(cache.cache_type, "immediate new-file miss")
    file.write_text("def test_longer_name(): pass\n")
    for cache in caches:
        if not cache.check(root=root, ext=["py"]).should_run:
            raise ValueError("ordinary source edit missed")

    for cache in caches:
        cache.invalidate()

    # Even an exact content hash cannot capture environment-driven case IDs.
    file.write_text(
        "import os, pytest\n@pytest.mark.parametrize('x', [os.environ['CASE']])\n"
        "def test_env(x): pass\n"
    )
    digest = native.hash_files(str(root), ["py"])
    for value in ("one", "two"):
        env = dict(
            os.environ,
            CASE=value,
            PYTHONPATH=os.pathsep.join(map(str, (ROOT / "launcher/src", ROOT / "python"))),
        )
        ids = subprocess.check_output(
            [sys.executable, "-m", "pyzest", "-n1", "--collect-only", "test_a.py"],
            cwd=root,
            env=env,
            text=True,
        )
        if ids.splitlines() != [f"test_a.py::test_env[{value}]"] or digest != native.hash_files(
            str(root), ["py"]
        ):
            raise ValueError("dynamic collection control failed")
    print("embedded hash caught edit, unchanged sources produced two distinct dynamic IDs")


def compare(target: Path, samples: int) -> None:
    sys.path.insert(0, str(target))
    with TemporaryDirectory() as temp:
        controls(Path(temp))
    for mode in ("manifest", "parse", "embedded", "two-layer", "hash"):
        # All arms use the same entry point. Only the preflight changes.
        code = f"import sys\nsys.path.insert(0, {str(target)!r})\n"
        if mode == "embedded":
            code += "from zccache.fingerprint import _native\n_native.hash_files('.', ['py'])"
        elif mode in {"two-layer", "hash"}:
            code += f"""from pathlib import Path
from zccache.fingerprint import FingerprintCache
cache = FingerprintCache(Path.cwd().parent / 'bench-cache', cache_type={mode!r})
result = cache.check(root=Path.cwd(), ext=["py"])
marker = Path.cwd().parent / 'seeded'
if marker.exists():
    if result.should_run:
        raise ValueError(result)
else:
    if not result.should_run:
        raise ValueError("unexpected cold hit")
    cache.mark_success()
    marker.touch()
"""
        with TemporaryDirectory() as temp:
            root = Path(temp) / "suite"
            root.mkdir()
            benchmark(mode, samples, root, preflight=code, metrics_dir=Path(temp))
            # In-process lower bound after imports, without the CLI.
            if mode in {"manifest", "parse"}:
                continue
            fp = importlib.import_module("zccache.fingerprint")
            native = importlib.import_module("zccache.fingerprint._native")
            cache = None
            if mode != "embedded":
                cache = fp.FingerprintCache(root.parent / "bench-cache", cache_type=mode)
            times = []
            for _ in range(samples):
                start = perf_counter()
                if mode == "embedded":
                    native.hash_files(str(root), ["py"])
                elif (
                    cache is not None
                    and (decision := cache.check(root=root, ext=["py"])).should_run
                ):
                    raise ValueError(decision)
                times.append((perf_counter() - start) * 1000)
            if cache is not None:
                cache.invalidate()
            print(mode, "warm preflight median ms", round(median(times), 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="isolated zccache installation directory")
    parser.add_argument("--samples", type=int, default=15)
    options = parser.parse_args()
    if options.samples < 1:
        parser.error("samples must be positive")
    require_release()
    compare(options.target.resolve(strict=True), options.samples)
    require_release()
