import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "test-key")
os.environ.setdefault("GROQ_API_KEY", "test-groq-key")

import pytest

import app as app_module


class FakeResponse:
    def __init__(self, data=None, status_code=200):
        self._data = data if data is not None else []
        self.status_code = status_code
        self.text = str(self._data)

    def json(self):
        return self._data


@pytest.fixture()
def client():
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@pytest.fixture()
def fake_db(monkeypatch):
    """Replace the Supabase helper with a scripted fake.

    Usage: fake_db.add("GET", "calls?id=eq.1", [{"id": "1"}])
    Matching is by HTTP method and path prefix; requests are recorded in .calls.
    """

    class FakeDb:
        def __init__(self):
            self.routes = []
            self.calls = []

        def add(self, method, path_prefix, data, status=200):
            self.routes.append((method, path_prefix, FakeResponse(data, status)))

        def __call__(self, method, path, **kwargs):
            self.calls.append((method, path, kwargs))
            for m, prefix, resp in self.routes:
                if m == method and path.startswith(prefix):
                    return resp
            return FakeResponse([], 200)

    fake = FakeDb()
    monkeypatch.setattr(app_module, "sb", fake)
    return fake
