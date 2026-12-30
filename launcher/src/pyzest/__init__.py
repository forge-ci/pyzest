"""PyZest CLI shared by the Python package and Rust executable."""

import os
import sys


def worker_args(args: list[str]) -> list[str]:
    """Select a positive width before Rustest starts any workers."""
    count = os.environ.get("PYZEST_WORKERS", "1")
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
    if not count.isascii() or not count.isdecimal() or int(count) < 1:
        raise ValueError("use a positive worker count, e.g. -n 2")
    return ["-n", count, *rest]


def main() -> int:
    args = sys.argv[1:]
    if args == ["--version"]:
        print("pyzest 0.1.0")
        return 0
    if args in (["-h"], ["--help"]):
        print("pyzest [-n N] [Rustest options] [paths]\n"
              "Workers default to PYZEST_WORKERS or 1. Use a positive integer.\n"
              "Run python -m rustest --help for engine options.")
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
        print("pyzest requires rustest==1.1.4 and pytest in the selected Python environment",
              file=sys.stderr)
        return 2
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
