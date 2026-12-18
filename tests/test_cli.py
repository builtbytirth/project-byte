"""Exercise the public module entry point in a fresh interpreter."""

import subprocess
import sys
from pathlib import Path

import pytest


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "byte", *args],
        cwd=Path(__file__).resolve().parents[1],
        env={"PYTHONPATH": "src", "PYTHONNOUSERSITE": "1"},
        capture_output=True,
        text=True,
        timeout=5,
    )


def test_startup():
    result = run_cli()
    assert result.returncode == 0, result.stderr
    assert result.stdout == "BYTE CLI started.\n"
    assert result.stderr == ""


def test_help():
    result = run_cli("--help")
    assert result.returncode == 0, result.stderr
    assert "usage: byte" in result.stdout
    assert "BYTE CLI started." not in result.stdout
    assert result.stderr == ""


@pytest.mark.parametrize("argument", ["--unknown", "run", "--he"])
def test_invalid_input(argument):
    result = run_cli(argument)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "unrecognized arguments" in result.stderr
    assert argument in result.stderr
