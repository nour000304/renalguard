"""Pytest configuration: isolate tests on a temporary SQLite database."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_tmp = pathlib.Path(tempfile.gettempdir()) / "renalguard_test.db"
for suffix in ("", "-wal", "-shm"):
    f = pathlib.Path(str(_tmp) + suffix)
    if f.exists():
        f.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.as_posix()}"
os.environ["LLM_PROVIDER"] = "offline"
