import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app.main import app  # noqa: E402
from app.ratelimit import contact_limiter, general_limiter, search_limiter  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    for lim in (general_limiter, search_limiter, contact_limiter):
        lim.hits.clear()
    with TestClient(app) as c:
        yield c
