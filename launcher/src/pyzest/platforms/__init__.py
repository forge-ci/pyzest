"""Host CPU limits, also embedded before the standalone CLI."""

import os
import sys


def _host_limit(count: int) -> int:
    if hasattr(os, "sched_getaffinity"):
        try:
            count = min(count, len(os.sched_getaffinity(0)))
        except OSError:
            pass
    if sys.platform == "linux":
        from pathlib import Path

        count = _quota_limit(count, Path("/proc/self/cgroup"), Path("/sys/fs/cgroup"))
    return max(1, count)


def _quota_limit(count: int, membership, root) -> int:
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
