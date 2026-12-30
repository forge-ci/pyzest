"""Nonstandard function metadata must go through normal collection."""

from pathlib import Path

import pytest

from .test_worker import collect_source, ids_of


@pytest.mark.parametrize("arg", ["", "missing"])
def test_custom_metadata_cannot_hide_test_flag(tmp_path: Path, arg: str) -> None:
    entries = collect_source(
        tmp_path,
        "test_hidden.py",
        f"""
        class Metadata(dict):
            def __bool__(self): return False

        def test_ok(): pass
        def test_hidden({arg}): assert False
        test_hidden.__dict__ = Metadata(__test__=False)
        """,
    )
    assert ids_of(entries) == ["test_hidden.py::test_ok"]
