"""Integration test with prooft and the pinned ci_lint checkout on PYTHONPATH."""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def test_proof() -> None:
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as temp:
        repo = Path(temp) / "repo"
        repo.mkdir()

        def run(*args: str, **env: str) -> str:
            return subprocess.check_output(
                args, cwd=repo, env={**os.environ, **env}, text=True
            ).strip()

        run("git", "init", "-q", "-b", "main")
        run("git", "config", "user.name", "fixture")
        run("git", "config", "user.email", "fixture@example.invalid")
        for name in ("ci.toml", "ci-attestations.yml"):
            (repo / name).write_bytes((root / name).read_bytes())
        run("git", "add", ".")
        run("git", "commit", "-qm", "base")
        base = run("git", "rev-parse", "HEAD")
        run("git", "switch", "-qc", "fixture")
        event = Path(temp) / "event"
        event.write_text(
            json.dumps(
                {"pull_request": {"author_association": "MEMBER", "user": {"login": "test"}}}
            )
        )

        def verify() -> str:
            output = Path(temp) / "out"
            output.write_text("")
            run(
                "bash",
                str(root / "ci/verify-proof.sh"),
                BASE=base,
                HEAD_SHA=run("git", "rev-parse", "HEAD"),
                GITHUB_EVENT_NAME="pull_request",
                GITHUB_EVENT_PATH=str(event),
                GITHUB_OUTPUT=str(output),
            )
            return output.read_text()

        # Some valid proofs are intentionally audited. Retain that safety check.
        for i in range(10):
            (repo / "sample.rs").write_text(f"// fixture {i}")
            run("git", "add", ".")
            run("git", "commit", "-qm", "sample")
            assert "skip_lint=true" not in verify()
            run("prooft", "run", "lint", "--", "true")
            run("prooft", "run", "py-static", "--", "true")
            outcome = verify()
            if "trust_reason=audit-sample" not in outcome:
                break
        assert "skip_lint=true" in outcome, outcome
        message = run("git", "log", "-1", "--format=%B")
        for invalid in (
            message.replace("rust/all/lint", "rust/host/lint"),
            "\n".join(line for line in message.splitlines() if "rust/all/lint" not in line),
        ):
            run("git", "commit", "--amend", "-qm", invalid)
            assert "skip_lint=true" not in verify()
        (repo / "sample.rs").write_text("// changed")
        run("git", "commit", "-qam", message, "--amend")
        assert "skip_lint=true" not in verify()
        (repo / "ci.toml").write_text("# changed")
        run("git", "commit", "-qam", "policy", "--amend")
        run("prooft", "run", "lint", "--", "true")
        run("prooft", "run", "py-static", "--", "true")
        assert "skip_lint=true" not in verify()


if __name__ == "__main__":
    test_proof()
