"""Shared test setup: a throwaway account database, and a signed-in user for tests that are not about sign-in."""

import os
import tempfile

os.environ["TAXSAATHI_AUTH_DB"] = os.path.join(tempfile.mkdtemp(prefix="taxsaathi-test-"), "users.db")

from src.api.auth import require_user  # noqa: E402
from src.api.main import app  # noqa: E402

app.dependency_overrides[require_user] = lambda: {"id": 0, "username": "tester"}
