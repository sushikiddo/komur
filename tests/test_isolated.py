"""conftest.ISOLATED_FILES içindeki test dosyalarını kendi pytest süreçlerinde çalıştırır."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ISOLATED_ENV, ISOLATED_FILES


@pytest.mark.parametrize("name", sorted(ISOLATED_FILES))
def test_runs_in_own_process(name):
    path = Path(__file__).with_name(name)
    env = dict(os.environ, **{ISOLATED_ENV: "1"})
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(path)],
                            cwd=path.parent.parent, env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=300)
    assert result.returncode == 0, (result.stdout[-4000:] + result.stderr[-2000:])
