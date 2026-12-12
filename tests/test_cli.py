import subprocess
import sys
from importlib.metadata import version

import pytest


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ([], "Price Hunter application bootstrap"),
        (["--help"], "Price Hunter application bootstrap"),
        (["--version"], version("price-hunter")),
    ],
)
def test_cli(args: list[str], expected: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "app", *args],
        capture_output=True,
        check=True,
        text=True,
    )

    assert expected in result.stdout
    assert result.stderr == ""
