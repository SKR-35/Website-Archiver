from importlib.metadata import version

import pytest

from website_archiver.cli import main


def test_help(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "Generic website archiver" in capsys.readouterr().out


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == version("website-archiver")


def test_no_arguments(capsys):
    assert main([]) == 0
    assert "usage:" in capsys.readouterr().out


def test_unknown_argument():
    with pytest.raises(SystemExit) as exc:
        main(["--unknown"])
    assert exc.value.code == 2
