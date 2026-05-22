from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx

from music_agent.agent import MusicCreationAgent
from music_agent.api import create_app, get_agent
from music_agent.config import Settings
from music_agent.providers.mock_provider import MockLLMProvider, MockMusicProvider
from music_agent.providers.suno_api_io_provider import SunoApiIoProvider


def build_test_client() -> TestClient:
    app: FastAPI = create_app()
    agent = MusicCreationAgent(
        settings=Settings(MUSIC_AGENT_USE_MOCKS=True, SUNO_CALLBACK_URL="https://example.test/callback"),
        llm_provider=MockLLMProvider(),
        music_provider=MockMusicProvider(),
    )
    app.dependency_overrides[get_agent] = lambda: agent
    return TestClient(app)


def test_health_endpoint() -> None:
    client = build_test_client()
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_root_serves_frontend() -> None:
    client = build_test_client()
    response = client.get("/")

    assert response.status_code == 200
    assert "Music Agent Studio" in response.text


def test_plan_endpoint_returns_questions() -> None:
    client = build_test_client()
    response = client.post(
        "/v1/plan",
        json={
            "idea": "做一首失恋但有希望感的中文流行歌，先别急着生成，先帮我确认需求。",
            "language_hint": "zh-CN",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["plan"]["summary"]
    assert payload["plan"]["questions"]


def test_compose_endpoint_returns_project() -> None:
    client = build_test_client()
    response = client.post(
        "/v1/compose",
        json={
            "idea": "做一首希望感的中文流行歌",
            "mode": "full_song",
            "render": True,
            "wait_for_render": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["project_id"]
    assert payload["project"]["arrangement"]["title"]


def test_render_project_endpoint_supports_lyrics_first_projects() -> None:
    client = build_test_client()
    created = client.post(
        "/v1/compose",
        json={
            "idea": "先确认歌词，再生成完整歌曲。",
            "mode": "lyrics_only",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]

    response = client.post(
        f"/v1/projects/{project_id}/render",
        json={
            "mode": "full_song",
            "wait_for_render": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["latest_render"]["task_id"]
    assert payload["project"]["mode"] == "full_song"


def test_replace_section_endpoint() -> None:
    client = build_test_client()
    created = client.post(
        "/v1/compose",
        json={
            "idea": "做一首希望感的中文流行歌",
            "mode": "full_song",
            "render": True,
        },
    )
    project_id = created.json()["project"]["project_id"]

    response = client.post(
        f"/v1/projects/{project_id}/replace-section",
        json={
            "feedback": "第二段加吉他主旋律。",
            "infill_start_seconds": 40,
            "infill_end_seconds": 60,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["latest_render"]["task_id"]


def test_download_lyrics_endpoint() -> None:
    client = build_test_client()
    created = client.post(
        "/v1/compose",
        json={
            "idea": "做一首希望感的中文流行歌",
            "mode": "full_song",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]

    response = client.get(f"/v1/projects/{project_id}/lyrics.txt")

    assert response.status_code == 200
    assert "attachment; filename=" in response.headers["content-disposition"]
    assert "[Verse]" in response.text


def test_download_score_endpoint() -> None:
    client = build_test_client()
    created = client.post(
        "/v1/compose",
        json={
            "idea": "鍋氫竴棣栧笇鏈涙劅鐨勪腑鏂囨祦琛屾瓕",
            "mode": "full_song",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]

    response = client.get(f"/v1/projects/{project_id}/score.musicxml")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.recordare.musicxml+xml")
    assert "attachment; filename=" in response.headers["content-disposition"]
    assert "<score-partwise" in response.text
    assert "<work-title>" in response.text


def test_download_score_endpoint_regenerates_missing_score() -> None:
    app: FastAPI = create_app()
    agent = MusicCreationAgent(
        settings=Settings(MUSIC_AGENT_USE_MOCKS=True, SUNO_CALLBACK_URL="https://example.test/callback"),
        llm_provider=MockLLMProvider(),
        music_provider=MockMusicProvider(),
    )
    app.dependency_overrides[get_agent] = lambda: agent
    client = TestClient(app)

    created = client.post(
        "/v1/compose",
        json={
            "idea": "Write a hopeful piano pop track.",
            "mode": "full_song",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]
    project = agent.get_project(project_id)
    assert project is not None
    project.score = None
    agent.store.save(project)

    response = client.get(f"/v1/projects/{project_id}/score.musicxml")

    assert response.status_code == 200
    assert "<score-partwise" in response.text
    refreshed = agent.get_project(project_id)
    assert refreshed is not None
    assert refreshed.score is not None


def test_download_audio_endpoint() -> None:
    client = build_test_client()
    created = client.post(
        "/v1/compose",
        json={
            "idea": "做一首希望感的中文流行歌",
            "mode": "full_song",
            "render": True,
        },
    )
    project = created.json()["project"]
    task_id = project["latest_render"]["task_id"]
    render = client.get(f"/v1/renders/{task_id}").json()
    audio_id = render["artifacts"][0]["audio_id"]

    with patch("music_agent.api.httpx.Client") as client_cls:
        upstream_client = client_cls.return_value.__enter__.return_value
        upstream_response = upstream_client.get.return_value
        upstream_response.content = b"fake-audio"
        upstream_response.headers = {"content-type": "audio/mpeg"}
        upstream_response.raise_for_status.return_value = None

        response = client.get(f"/v1/renders/{task_id}/artifacts/{audio_id}/download")

    assert response.status_code == 200
    assert response.content == b"fake-audio"
    assert "attachment; filename=" in response.headers["content-disposition"]


def test_render_status_returns_pending_when_suno_query_is_temporarily_unavailable() -> None:
    provider = SunoApiIoProvider(
        api_key="test-key",
        base_url="https://example.test",
        model="suno-v5-5",
        poll_interval_seconds=1,
        max_wait_seconds=10,
    )

    def fake_request_json(method: str, path: str, **kwargs):
        raise httpx.HTTPStatusError(
            "service unavailable",
            request=httpx.Request("POST", "https://example.test/api/music/query"),
            response=httpx.Response(503, request=httpx.Request("POST", "https://example.test/api/music/query")),
        )

    provider._request_json = fake_request_json  # type: ignore[method-assign]

    result = provider.get_render_status("task-123")

    assert result.task_id == "task-123"
    assert result.status.value == "PENDING"
    assert result.raw_response["_recoverable"] is True
    assert "temporarily unavailable" in result.raw_response["message"]
