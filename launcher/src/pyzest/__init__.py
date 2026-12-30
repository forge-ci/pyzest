"""PyZest CLI shared by the Python package and Rust executable."""

import os
import sys

# The standalone binary prepends these definitions to its Python script.
if __package__ == "pyzest":
    from .platforms import _host_limit


def _auto_workers() -> int:
    count = getattr(os, "process_cpu_count", os.cpu_count)() or 1
    return _host_limit(count)


def parse_worker_args(args: list[str], count: str = "auto") -> tuple[str, list[str]]:
    """Return the requested width and remaining arguments before host sizing."""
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
    return count, rest


def worker_args(args: list[str]) -> list[str]:
    """Select a positive width before Rustest starts any workers."""
    count, rest = parse_worker_args(args, os.environ.get("PYZEST_WORKERS", "auto"))
    if count in ("auto", "logical"):
        count = str(_auto_workers())
    if not count.isascii() or not count.isdecimal() or int(count) < 1:
        raise ValueError("use auto, logical or a positive worker count")
    return ["-n", count, *rest]


def main() -> int:
    args = sys.argv[1:]
    if args and args[0].startswith("test_"):
        from pyzest.small import try_small

        result = try_small(args)
        if result is not None:
            return result
    if args == ["--version"]:
        print("pyzest 0.2.3")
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
            "pyzest requires the PyZest wheel in the selected Python environment",
            file=sys.stderr,
        )
        return 2
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
