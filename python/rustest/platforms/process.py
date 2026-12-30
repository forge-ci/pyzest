"""Process-group operations for handed pytest runs."""

import os
import sys

from . import windows


def replace_python(command: list[str]) -> None:
    sys.stdout.flush()
    os.execv(sys.executable, command)


def interrupt_group(pid: int) -> None:
    import signal

    os.killpg(pid, signal.SIGINT)


def terminate_tree(pid: int) -> None:
    if windows():
        import subprocess

        _ = subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, check=False
        )
    else:
        import signal

        os.killpg(pid, signal.SIGKILL)
