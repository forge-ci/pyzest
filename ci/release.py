"""Gate the launcher release independently of the upstream engine manifests."""

import os
from pathlib import Path
import re
import subprocess
import tomllib


def version(python: str, rust: str) -> str:
    if python != rust or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", python):
        raise ValueError(f"expected matching stable launcher versions, got {python!r} and {rust!r}")
    return python


def candidate(previous: str, current: str, ref: str, dry_run: bool) -> bool:
    if dry_run or ref != "refs/heads/main" or current == previous:
        return False
    if tuple(map(int, current.split("."))) < tuple(map(int, previous.split("."))):
        raise ValueError("launcher version decreased")
    return True


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def launcher_version() -> str:
    project = tomllib.loads(Path("launcher/pyproject.toml").read_text())["project"]
    package = tomllib.loads(Path("launcher/Cargo.toml").read_text())["package"]
    if project["name"] != "pyzest" or package["name"] != "pyzest":
        raise ValueError("expected PyZest launcher packages")
    return version(project["version"], package["version"])


def main() -> None:
    current = launcher_version()
    head = git("rev-parse", "HEAD")
    if head != os.environ["GITHUB_SHA"]:
        raise ValueError("checkout does not match the event")
    before = os.environ.get("BEFORE") or head + "^"
    previous = tomllib.loads(git("show", f"{before}:launcher/pyproject.toml"))["project"]["version"]
    ship = candidate(previous, current, os.environ["GITHUB_REF"], os.environ["DRY_RUN"] != "false")
    tag = f"v{current}"
    if ship and git("tag", "--list", tag, current):
        raise ValueError(f"tag for {current} already exists")
    print(f"PyZest {previous} -> {current} at {head}, publish={ship}")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"publish={str(ship).lower()}", file=output)
        print(f"tag={tag}", file=output)


if __name__ == "__main__":
    main()
