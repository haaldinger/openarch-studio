import csv
import json
from pathlib import Path
import httpx
import respx
import pytest

from app import demo_setup
from fastapi.testclient import TestClient
from app.auth import COOKIE_NAME
from app.config import Settings
from app.main import create_app
from app.models import Credentials


@pytest.fixture
def comicverse_export(tmp_path: Path) -> Path:
    with (tmp_path / "characters.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["id", "name", "realName", "deck", "source", "sourceUrl", "method"])
        writer.writeheader()
        writer.writerow({"id": "char:1", "name": "Test Hero", "realName": "Test Person", "deck": "A fixture hero", "source": "fixture", "sourceUrl": "https://example.test/1", "method": "structured"})
    with (tmp_path / "relationships.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["sourceId", "sourceName", "sourceType", "relation", "targetId", "targetName", "targetType"])
        writer.writeheader()
        writer.writerow({"sourceId": "char:1", "sourceName": "Test Hero", "sourceType": "Character", "relation": "MEMBER_OF", "targetId": "team:1", "targetName": "Test Team", "targetType": "Team"})
        writer.writerow({"sourceId": "char:1", "sourceName": "Test Hero", "sourceType": "Character", "relation": "PUBLISHED_BY", "targetId": "publisher:1", "targetName": "Marvel", "targetType": "Publisher"})
    return tmp_path


def test_comicverse_profile_preserves_source_relationships_and_provenance(comicverse_export: Path) -> None:
    profiles = demo_setup.comicverse_profiles(comicverse_export)
    assert len(profiles) == 1
    profile = profiles[0]
    assert profile["collection"] == "Marvel"
    assert "fixture" in profile["text"]
    assert "https://example.test/1" in profile["text"]
    assert "Test Hero MEMBER_OF Test Team" in profile["text"]
    assert ("char:1", "team:1", "MEMBER_OF") in profile["graph"].relations
    assert profile["graph"].entities["team:1"]["type"] == "Organization"


def test_comicverse_setup_is_disabled_in_baseline_mode(settings: Settings) -> None:
    demo_file = str(Path(__file__).resolve().parents[2] / "demo" / "openarch-users.yml")
    app = create_app(settings.model_copy(update={"demo_mode": True, "demo_users_file": demo_file, "baseline_mode": True}))
    client = TestClient(app)
    client.cookies.set(COOKIE_NAME, app.state.sessions.create(Credentials(username="admin", password="password")))
    response = client.post("/api/demo/comicverse")
    assert response.status_code == 403
    assert "disabled" in response.json()["detail"]


@respx.mock
def test_comicverse_retry_resumes_missing_enrichment_without_reupload(settings: Settings, comicverse_export: Path) -> None:
    (comicverse_export / "manifest.json").write_text(json.dumps({"folders": {"Marvel": "folder-1"}, "documents": {"char:1": "document-1"}}))
    demo_file = str(Path(__file__).resolve().parents[2] / "demo" / "openarch-users.yml")
    app = create_app(settings.model_copy(update={"demo_mode": True, "demo_users_file": demo_file, "comicverse_dir": str(comicverse_export)}))
    respx.post("http://openarch.test/api/query").mock(return_value=httpx.Response(200, json={"documents": [{"sys_id": "folder-1", "sys_title": "Comicverse · Marvel"}]}))
    respx.get("http://openarch.test/api/documents/document-1").mock(return_value=httpx.Response(200, json={"sys_id": "document-1", "sys_mixinTypes": []}))
    with TestClient(app) as client:
        client.cookies.set(COOKIE_NAME, app.state.sessions.create(Credentials(username="admin", password="password")))
        response = client.post("/api/demo/comicverse")
        assert response.status_code == 200
        assert response.json()["documents"] == 1
        assert len(response.json()["jobs"]) == 1
        assert json.loads((comicverse_export / "manifest.json").read_text())["documents"] == {"char:1": "document-1"}