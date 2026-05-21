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
            idea="写一首失恋但有希望感的中文流行歌，先帮我把需求确认清楚。",
            language_hint="zh-CN",
        )
    )

    assert response.plan.summary
    assert response.plan.questions
    assert response.plan.questions[0].options


def test_compose_full_song_creates_project_with_render() -> None:
    agent = build_agent()

    response = agent.compose(
        CompositionRequest(
            idea="写一首中文流行分手歌，但结尾要有希望感。",
            mode=SongMode.full_song,
            render=True,
        )
    )

    assert response.project.spec.genre
    assert response.project.lyrics is not None
    assert response.project.score is not None
    assert response.project.score.measures
    assert response.project.latest_render is not None
    assert response.project.latest_render.status.value == "SUCCESS"


def test_compose_instrumental_skips_lyrics() -> None:
    agent = build_agent()

    response = agent.compose(
        CompositionRequest(
            idea="做一段城市夜景感的伴奏。",
            mode=SongMode.instrumental,
            render=True,
        )
    )

    assert response.project.lyrics is None
    assert response.project.score is not None
    assert response.project.latest_render is not None


def test_revision_preserves_project_and_appends_feedback() -> None:
    agent = build_agent()
    created = agent.compose(
        CompositionRequest(
            idea="写一首中文流行歌。",
            mode=SongMode.full_song,
            render=False,
        )
    )

    feedback = "副歌更洗脑一点，主歌更口语化。"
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
        CompositionRequest(
            idea="先写一版中文歌词，确认方向以后再出歌。",
            mode=SongMode.lyrics_only,
            render=False,
        )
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
        CompositionRequest(
            idea="做一首电子流行歌。",
            mode=SongMode.full_song,
            render=True,
        )
    )

    replaced = agent.replace_section(
        created.project.project_id,
        SectionReplaceRequest(
            feedback="第二段换成更明显的吉他 lead。",
            infill_start_seconds=45,
            infill_end_seconds=65,
        ),
    )

    assert replaced.project.latest_render is not None
    assert replaced.project.revision_history[-1].startswith("[replace-section]")


def test_extend_track_returns_extended_render() -> None:
    agent = build_agent()
    created = agent.compose(
        CompositionRequest(
            idea="做一首适合短视频 montage 的伴奏。",
            mode=SongMode.instrumental,
            render=True,
        )
    )

    extended = agent.extend_track(
        created.project.project_id,
        ExtendTrackRequest(
            feedback="在 60 秒后继续推进，鼓再抬一点。",
            continue_at_seconds=60,
        ),
    )

    assert extended.project.latest_render is not None
    assert extended.project.latest_render.raw_response["continue_at_seconds"] == 60
    assert extended.project.score is not None


def test_ensure_project_score_regenerates_missing_score() -> None:
    agent = build_agent()
    created = agent.compose(
        CompositionRequest(
            idea="Write a reflective pop ballad.",
            mode=SongMode.full_song,
            render=False,
        )
    )

    created.project.score = None
    agent.store.save(created.project)

    refreshed = agent.ensure_project_score(created.project.project_id)

    assert refreshed.score is not None
    assert refreshed.score.measures
