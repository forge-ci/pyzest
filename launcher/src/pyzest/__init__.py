"""PyZest CLI shared by the Python package and Rust executable."""

import os
import sys


def _auto_workers() -> int:
    """Resolve the current process's CPU budget before starting the pool."""
    count = getattr(os, "process_cpu_count", os.cpu_count)() or 1
    if hasattr(os, "sched_getaffinity"):
        try:
            count = min(count, len(os.sched_getaffinity(0)))
        except OSError:
            pass
    if sys.platform == "linux":
        from pathlib import Path

        count = _quota_limit(count, Path("/proc/self/cgroup"), Path("/sys/fs/cgroup"))
    return max(1, count)


def _quota_limit(count, membership, root):
    """Include tighter ancestor quotas and the visible cgroup namespace root."""
    try:
        path = next(
            line[3:] for line in membership.read_text().splitlines() if line.startswith("0::/")
        )
    except (OSError, StopIteration):
        path = "/"
    group = root
    for part in path.split("/"):
        if part == "..":
            break
        group = group / part
        try:
            quota, period = (group / "cpu.max").read_text().split()
            if quota != "max":
                count = min(count, max(1, int(quota) // int(period)))
        except (OSError, ValueError, ZeroDivisionError):
            continue
    return count


def worker_args(args: list[str]) -> list[str]:
    """Select a positive width before Rustest starts any workers."""
    count = os.environ.get("PYZEST_WORKERS", "auto")
    rest = []
    it = iter(args)
    for arg in it:
        if arg == "--":
            rest.extend([arg, *it])
            break
        if arg in ("-n", "--workers", "--numprocesses"):
            count = next(it, "")
        elif arg.startswith(("--workers=", "--numprocesses=")):
            count = arg.split("=", 1)[1]
        elif arg.startswith("-n"):
            count = arg[2:].removeprefix("=")
        else:
            rest.append(arg)
    if count in ("auto", "logical"):
        count = str(_auto_workers())
    if not count.isascii() or not count.isdecimal() or int(count) < 1:
        raise ValueError("use auto, logical or a positive worker count")
    return ["-n", count, *rest]


def main() -> int:
    args = sys.argv[1:]
    if args == ["--version"]:
        print("pyzest 0.1.2")
        return 0
    if args in (["-h"], ["--help"]):
        print(
            "pyzest [-n N] [Rustest options] [paths]\n"
            "Workers default to PYZEST_WORKERS or auto. Use auto, logical or a positive integer.\n"
            "Run python -m rustest --help for engine options."
        )
        return 0
    try:
        argv = worker_args(args)
    except ValueError as error:
        print(f"pyzest: {error}", file=sys.stderr)
        return 2
    try:
        from rustest.cli import main as run
    except ModuleNotFoundError as error:
        if error.name != "rustest":
            raise
        print(
            "pyzest requires rustest==1.1.4 and pytest in the selected Python environment",
            file=sys.stderr,
        )
        return 2
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
