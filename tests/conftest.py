"""Shared test setup.

Two things matter here:

1. The repository root goes on sys.path, so `backend.app` and `aegisx` import
   the same way they do when the server runs.

2. The API tests get their OWN database. They create payments, escalate cases
   (which freezes accounts) and deliberately tamper with the audit log to prove
   the chain notices. Doing that to backend/aegisx.db would quietly corrupt the
   demo the project is graded on.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TEST_DB = Path(tempfile.gettempdir()) / "aegisx_test.db"
_TEST_DB.unlink(missing_ok=True)

os.environ["AEGISX_ENV"] = "development"
os.environ["AEGISX_DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ.setdefault("AEGISX_DEMO_PASSWORD", "test-password-not-a-secret")
