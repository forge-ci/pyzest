"""Native side effects exercised by the dependency and cleanup tests."""

import os
import sys


def identity_routes():
    import platform

    return platform.node, platform.system, platform.uname


def read_registry() -> None:
    import winreg

    winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"))  # ty: ignore[missing-attribute]


def uname():
    return os.uname()


def load_library() -> None:
    import ctypes
    import ctypes.util

    library = ctypes.util.find_library("c") or ctypes.util.find_library("msvcrt")
    _ = ctypes.CDLL(library)


def alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            _ = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259  # STILL_ACTIVE
        finally:
            _ = kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def interrupt(child) -> None:
    import signal

    if sys.platform == "win32":
        child.kill()
    else:
        child.send_signal(signal.SIGTERM)


def kill(pid: int) -> None:
    import signal
    import subprocess

    if sys.platform == "win32":
        _ = subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], check=False)
    else:
        os.kill(pid, signal.SIGKILL)
