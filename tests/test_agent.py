from music_agent.agent import MusicCreationAgent
from music_agent.config import Settings
from music_agent.models import (
    CompositionRequest,
    ExtendTrackRequest,
    PlanningRequest,
    ProjectRenderRequest,
    RevisionRequest,
    SectionReplaceRequest,
    SongMode,
)
from music_agent.providers.mock_provider import MockLLMProvider, MockMusicProvider


TEST_USER_ID = "user-test-1"


def build_agent() -> MusicCreationAgent:
    settings = Settings(
        MUSIC_AGENT_USE_MOCKS=True,
        SUNO_CALLBACK_URL="https://example.test/callback",
    )
    return MusicCreationAgent(
        settings=settings,
        llm_provider=MockLLMProvider(),
        music_provider=MockMusicProvider(),
    )


def test_plan_returns_questions_before_generation() -> None:
    agent = build_agent()

    response = agent.plan(
        PlanningRequest(
            idea="Write a hopeful Mandarin pop song and help me clarify the brief first.",
            language_hint="zh-CN",
        )
    )

    assert response.plan.summary
    assert response.plan.questions
    assert response.plan.questions[0].options


def test_compose_full_song_creates_project_with_render() -> None:
    agent = build_agent()

    response = agent.compose(
        TEST_USER_ID,
        CompositionRequest(
            idea="Write a hopeful Mandarin breakup-pop song.",
            mode=SongMode.full_song,
            render=True,
        ),
    )

    assert response.project.owner_user_id == TEST_USER_ID
    assert response.project.spec.genre
    assert response.project.lyrics is not None
    assert response.project.score is not None
    assert response.project.score.measures
    assert response.project.latest_render is not None
    assert response.project.latest_render.status.value == "SUCCESS"


def test_compose_instrumental_skips_lyrics() -> None:
    agent = build_agent()

    response = agent.compose(
        TEST_USER_ID,
        CompositionRequest(
            idea="Make a cinematic night-drive instrumental.",
            mode=SongMode.instrumental,
            render=True,
        ),
    )

    assert response.project.lyrics is None
    assert response.project.score is not None
    assert response.project.latest_render is not None


def test_revision_preserves_project_and_appends_feedback() -> None:
    agent = build_agent()
    created = agent.compose(
        TEST_USER_ID,
        CompositionRequest(
            idea="Write a Mandarin pop song.",
            mode=SongMode.full_song,
            render=False,
        ),
    )

    feedback = "Make the chorus more catchy and the verse more conversational."
    revised = agent.revise(
        created.project.project_id,
        RevisionRequest(
            feedback=feedback,
            render=False,
        ),
    )

    assert revised.project.project_id == created.project.project_id
    assert revised.project.revision_history[-1] == feedback
    assert revised.project.arrangement.title


def test_render_project_allows_lyrics_first_flow_to_continue() -> None:
    agent = build_agent()
    created = agent.compose(
        TEST_USER_ID,
        CompositionRequest(
            idea="Draft lyrics first, then render later.",
            mode=SongMode.lyrics_only,
            render=False,
        ),
    )

    rendered = agent.render_project(
        created.project.project_id,
        ProjectRenderRequest(
            mode=SongMode.full_song,
            wait_for_render=False,
        ),
    )

    assert rendered.project.latest_render is not None
    assert rendered.project.mode == SongMode.full_song


def test_replace_section_uses_existing_render() -> None:
    agent = build_agent()
    created = agent.compose(
        TEST_USER_ID,
        CompositionRequest(
            idea="Make an electronic pop track.",
            mode=SongMode.full_song,
            render=True,
        ),
    )

    replaced = agent.replace_section(
        created.project.project_id,
        SectionReplaceRequest(
            feedback="Replace the second section with a more obvious lead.",
            infill_start_seconds=45,
            infill_end_seconds=65,
        ),
    )

    assert replaced.project.latest_render is not None
    assert replaced.project.revision_history[-1].startswith("[replace-section]")


def test_extend_track_returns_extended_render() -> None:
    agent = build_agent()
    created = agent.compose(
        TEST_USER_ID,
        CompositionRequest(
            idea="Make an instrumental for a montage sequence.",
            mode=SongMode.instrumental,
            render=True,
        ),
    )

    extended = agent.extend_track(
        created.project.project_id,
        ExtendTrackRequest(
            feedback="Continue after 60 seconds and push the drums harder.",
            continue_at_seconds=60,
        ),
    )

    assert extended.project.latest_render is not None
    assert extended.project.latest_render.raw_response["continue_at_seconds"] == 60
    assert extended.project.score is not None


def test_ensure_project_score_regenerates_missing_score() -> None:
    agent = build_agent()
    created = agent.compose(
        TEST_USER_ID,
        CompositionRequest(
            idea="Write a reflective pop ballad.",
            mode=SongMode.full_song,
            render=False,
        ),
    )

    created.project.score = None
    agent.store.save_project(created.project)

    refreshed = agent.ensure_project_score(created.project.project_id)

    assert refreshed.score is not None
    assert refreshed.score.measures
