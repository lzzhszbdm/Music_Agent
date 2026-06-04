from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx

from music_agent.agent import MusicCreationAgent
from music_agent.api import create_app, get_agent, get_auth_service, get_project_access_service, get_rate_limiter, get_store
from music_agent.auth import generate_salt, hash_password
from music_agent.config import Settings
from music_agent.models import UserAccount
from music_agent.providers.mock_provider import MockLLMProvider, MockMusicProvider
from music_agent.rate_limit import MemoryRateLimiter
from music_agent.providers.suno_api_io_provider import SunoApiIoProvider
from music_agent.services import AuthService, ProjectAccessService
from music_agent.store import InMemoryProjectStore


def build_test_client() -> tuple[TestClient, InMemoryProjectStore]:
    app: FastAPI = create_app()
    store = InMemoryProjectStore()
    salt = generate_salt()
    user = UserAccount(
        username="demo",
        display_name="Demo User",
        password_salt=salt,
        password_hash=hash_password("secret123", salt),
    )
    other_salt = generate_salt()
    other_user = UserAccount(
        username="other",
        display_name="Other User",
        password_salt=other_salt,
        password_hash=hash_password("secret456", other_salt),
    )
    store.save_user(user)
    store.save_user(other_user)

    agent = MusicCreationAgent(
        settings=Settings(MUSIC_AGENT_USE_MOCKS=True, SUNO_CALLBACK_URL="https://example.test/callback"),
        llm_provider=MockLLMProvider(),
        music_provider=MockMusicProvider(),
        store=store,
    )
    limiter = MemoryRateLimiter()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_agent] = lambda: agent
    app.dependency_overrides[get_auth_service] = lambda: AuthService(store, agent.settings)
    app.dependency_overrides[get_project_access_service] = lambda: ProjectAccessService(store)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    return TestClient(app), store


def login_headers(client: TestClient, username: str = "demo", password: str = "secret123") -> dict[str, str]:
    response = client.post(
        "/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    token = response.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint() -> None:
    client, _ = build_test_client()
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_ready_endpoint_in_mock_mode() -> None:
    client, _ = build_test_client()
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["ready"] is True


def test_root_serves_frontend() -> None:
    client, _ = build_test_client()
    response = client.get("/")

    assert response.status_code == 200
    assert "Music Agent Studio" in response.text


def test_login_and_me_endpoint() -> None:
    client, _ = build_test_client()
    headers = login_headers(client)

    response = client.get("/v1/auth/me", headers=headers)

    assert response.status_code == 200
    assert response.json()["user"]["username"] == "demo"


def test_plan_endpoint_returns_questions_without_login() -> None:
    client, _ = build_test_client()
    response = client.post(
        "/v1/plan",
        json={
            "idea": "Help me refine a Mandarin pop brief first.",
            "language_hint": "zh-CN",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["plan"]["summary"]
    assert payload["plan"]["questions"]


def test_compose_endpoint_returns_project_for_logged_in_user() -> None:
    client, _ = build_test_client()
    headers = login_headers(client)

    response = client.post(
        "/v1/compose",
        headers=headers,
        json={
            "idea": "Make a hopeful Mandarin pop song.",
            "mode": "full_song",
            "render": True,
            "wait_for_render": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["project_id"]
    assert payload["project"]["arrangement"]["title"]


def test_projects_list_only_returns_current_users_projects() -> None:
    client, store = build_test_client()
    demo_headers = login_headers(client, "demo", "secret123")
    other_headers = login_headers(client, "other", "secret456")

    demo_user = store.get_user_by_username("demo")
    other_user = store.get_user_by_username("other")
    assert demo_user is not None and other_user is not None

    store.save_project(
        MusicCreationAgent(
            settings=Settings(MUSIC_AGENT_USE_MOCKS=True),
            llm_provider=MockLLMProvider(),
            music_provider=MockMusicProvider(),
            store=store,
        ).compose(
            demo_user.user_id,
            json_to_request({
                "idea": "demo project",
                "mode": "full_song",
                "render": False,
            }),
        ).project
    )
    store.save_project(
        MusicCreationAgent(
            settings=Settings(MUSIC_AGENT_USE_MOCKS=True),
            llm_provider=MockLLMProvider(),
            music_provider=MockMusicProvider(),
            store=store,
        ).compose(
            other_user.user_id,
            json_to_request({
                "idea": "other project",
                "mode": "full_song",
                "render": False,
            }),
        ).project
    )

    demo_response = client.get("/v1/projects", headers=demo_headers)
    other_response = client.get("/v1/projects", headers=other_headers)

    assert demo_response.status_code == 200
    assert other_response.status_code == 200
    assert len(demo_response.json()["projects"]) == 1
    assert len(other_response.json()["projects"]) == 1
    assert demo_response.json()["projects"][0]["project_id"] != other_response.json()["projects"][0]["project_id"]


def test_user_cannot_access_another_users_project() -> None:
    client, _ = build_test_client()
    demo_headers = login_headers(client, "demo", "secret123")
    other_headers = login_headers(client, "other", "secret456")

    created = client.post(
        "/v1/compose",
        headers=demo_headers,
        json={
            "idea": "Private demo song",
            "mode": "full_song",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]

    response = client.get(f"/v1/projects/{project_id}", headers=other_headers)

    assert response.status_code == 403


def test_render_project_endpoint_supports_lyrics_first_projects() -> None:
    client, _ = build_test_client()
    headers = login_headers(client)
    created = client.post(
        "/v1/compose",
        headers=headers,
        json={
            "idea": "Confirm lyrics first, then render the full track.",
            "mode": "lyrics_only",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]

    response = client.post(
        f"/v1/projects/{project_id}/render",
        headers=headers,
        json={
            "mode": "full_song",
            "wait_for_render": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["project"]["latest_render"]["task_id"]
    assert payload["project"]["mode"] == "full_song"


def test_download_lyrics_endpoint() -> None:
    client, _ = build_test_client()
    headers = login_headers(client)
    created = client.post(
        "/v1/compose",
        headers=headers,
        json={
            "idea": "Make a hopeful Mandarin pop song",
            "mode": "full_song",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]

    response = client.get(f"/v1/projects/{project_id}/lyrics.txt", headers=headers)

    assert response.status_code == 200
    assert "attachment; filename=" in response.headers["content-disposition"]
    assert "[Verse]" in response.text


def test_download_score_endpoint_regenerates_missing_score() -> None:
    client, store = build_test_client()
    headers = login_headers(client)
    created = client.post(
        "/v1/compose",
        headers=headers,
        json={
            "idea": "Write a hopeful piano pop track.",
            "mode": "full_song",
            "render": False,
        },
    )
    project_id = created.json()["project"]["project_id"]
    project = store.get_project(project_id)
    assert project is not None
    project.score = None
    store.save_project(project)

    response = client.get(f"/v1/projects/{project_id}/score.musicxml", headers=headers)

    assert response.status_code == 200
    assert "<score-partwise" in response.text
    refreshed = store.get_project(project_id)
    assert refreshed is not None
    assert refreshed.score is not None


def test_download_audio_endpoint() -> None:
    client, _ = build_test_client()
    headers = login_headers(client)
    created = client.post(
        "/v1/compose",
        headers=headers,
        json={
            "idea": "Make a hopeful Mandarin pop song",
            "mode": "full_song",
            "render": True,
        },
    )
    project = created.json()["project"]
    task_id = project["latest_render"]["task_id"]
    render = client.get(f"/v1/renders/{task_id}", headers=headers).json()
    audio_id = render["artifacts"][0]["audio_id"]

    with patch("music_agent.api.httpx.Client") as client_cls:
        upstream_client = client_cls.return_value.__enter__.return_value
        upstream_response = upstream_client.get.return_value
        upstream_response.content = b"fake-audio"
        upstream_response.headers = {"content-type": "audio/mpeg"}
        upstream_response.raise_for_status.return_value = None

        response = client.get(
            f"/v1/renders/{task_id}/artifacts/{audio_id}/download",
            headers=headers,
        )

    assert response.status_code == 200
    assert response.content == b"fake-audio"
    assert "attachment; filename=" in response.headers["content-disposition"]


def test_render_status_persists_latest_result_to_project() -> None:
    client, store = build_test_client()
    headers = login_headers(client)
    created = client.post(
        "/v1/compose",
        headers=headers,
        json={
            "idea": "Make a hopeful Mandarin pop song",
            "mode": "full_song",
            "render": True,
        },
    )
    project = created.json()["project"]
    project_id = project["project_id"]
    task_id = project["latest_render"]["task_id"]

    response = client.get(f"/v1/renders/{task_id}", headers=headers)

    assert response.status_code == 200
    stored_project = store.get_project(project_id)
    assert stored_project is not None
    assert stored_project.latest_render is not None
    assert stored_project.latest_render.task_id == task_id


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


def json_to_request(payload: dict):
    from music_agent.models import CompositionRequest

    return CompositionRequest(**payload)
