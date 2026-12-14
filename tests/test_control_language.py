"""Exercise status output without invoking the service manager or reading a pairing code."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "settings, chinese",
    [
        ({}, False),
        ({"LANG": "fr_FR.UTF-8"}, False),
        ({"LANG": "zh_CN.UTF-8"}, True),
        ({"LC_MESSAGES": "zh-Hant", "LANG": "en_US"}, True),
        ({"LC_ALL": "C", "LC_MESSAGES": "zh_TW", "LANG": "zh"}, False),
        ({"LC_ALL": "", "LC_MESSAGES": "", "LANG": "ZH"}, True),
    ],
)
def test_terminal_language(tmp_path, settings, chinese):
    # The script sets a working directory and umask. Isolate both in a child process.
    folder = tmp_path / "scripts"
    folder.mkdir()
    shutil.copyfile(Path(__file__).resolve().parents[1] / "scripts/control.py", folder / "control.py")
    output = subprocess.check_output(
        [sys.executable, "-I", "-c",
         "import runpy; runpy.run_path('scripts/control.py')['show']('192.168.1.42')"],
        cwd=tmp_path, env=settings, encoding="utf-8",
    )
    assert ("已启动" if chinese else "is running") in output
    assert ("未加密" if chinese else "unencrypted") in output
    assert "http://127.0.0.1:8765" in output and "http://192.168.1.42:8765" in output
    assert "pairing.txt" in output
