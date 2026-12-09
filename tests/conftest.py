import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def sample():
    def _read(name: str) -> str:
        return (ROOT / "samples" / name).read_text()
    return _read
