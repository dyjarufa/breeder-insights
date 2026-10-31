from datetime import date

import pytest
import requests

from pipeline import ingest

AS_OF = date(2026, 10, 30)


class FakeResponse:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text


def test_saved_usda_response_is_reused(tmp_path, monkeypatch):
    (tmp_path / f"usda_harvest_{AS_OF}.csv").write_text("state\nIA\n")
    monkeypatch.setattr(ingest.requests, "get", lambda *a, **k: pytest.fail("called the API"))
    assert ingest.fetch_usda_harvest(AS_OF, tmp_path)["state"].tolist() == ["IA"]


def test_usda_error_does_not_show_the_key(tmp_path, monkeypatch):
    monkeypatch.setenv("NASS_API_KEY", "secret-key")
    monkeypatch.setattr(ingest.requests, "get", lambda *a, **k: FakeResponse(401, "unauthorized"))
    with pytest.raises(RuntimeError) as error:
        ingest.fetch_usda_harvest(AS_OF, tmp_path)
    assert "401" in str(error.value)
    assert "secret-key" not in str(error.value)


def test_connection_error_does_not_show_the_key(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("url: /api_GET/?key=secret-key")

    monkeypatch.setenv("NASS_API_KEY", "secret-key")
    monkeypatch.setattr(ingest.requests, "get", fail)
    with pytest.raises(RuntimeError) as error:
        ingest.fetch_usda_harvest(AS_OF, tmp_path)
    assert "secret-key" not in str(error.value)
    assert error.value.__cause__ is None


def test_missing_key_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "load_dotenv", lambda *a: None)
    monkeypatch.delenv("NASS_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="NASS_API_KEY is not set"):
        ingest.fetch_usda_harvest(AS_OF, tmp_path)


def test_saved_usdm_map_is_reused(tmp_path, monkeypatch):
    (tmp_path / "usdm_20260721.json").write_text("{}")
    monkeypatch.setattr(ingest.requests, "get", lambda *a, **k: pytest.fail("called the API"))
    ingest.fetch_usdm_maps([date(2026, 7, 21)], tmp_path)
