"""Cheap dynamic host probes shared by the CLI and worker."""

import os
import sys


def host_tag() -> str:
    return sys.platform


def windows() -> bool:
    return sys.platform == "win32"


def terminal_margin() -> int:
    return int(windows())


def env_key(name: str) -> str:
    return name.upper() if os.name == "nt" else name


def machine_identity_code():
    import platform

    return platform.uname.__code__
