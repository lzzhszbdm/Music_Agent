from __future__ import annotations

from typing import Any
from uuid import uuid4

from music_agent.models import (
    ArrangementPlan,
    PlanningDraft,
    PlanningOption,
    PlanningQuestion,
    PlanningQuestionKey,
    RenderArtifact,
    RenderResult,
    RenderStatus,
    SongMode,
)
from music_agent.providers.base import LLMProvider, MusicProvider, T


class MockLLMProvider(LLMProvider):
    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        data: dict[str, Any]
        name = schema.__name__

        if name == "SongSpec":
            data = {
                "language": "zh-CN" if ("中文" in user_prompt or "zh-CN" in user_prompt) else "en",
                "genre": "Mandopop" if "zh-CN" in user_prompt else "Pop",
                "mood": ["bittersweet", "hopeful"],
                "tempo_bpm": 96,
                "key": "A Major",
                "instruments": ["piano", "tight drums", "warm bass", "airy pad"],
                "vocal_style": "emotive female pop vocal",
                "song_structure": ["verse", "pre_chorus", "chorus", "verse", "chorus", "bridge", "chorus"],
                "target_duration_seconds": 165,
                "references": [],
                "negative_tags": ["screamo", "lo-fi distortion"],
            }
        elif name == "LyricsDraft":
            data = {
                "summary": "A breakup song that moves from pain to resilience.",
                "selected_index": 0,
                "candidates": [
                    {
                        "title": "天亮以后",
                        "hook": "天亮以后 我会把眼泪唱成风景",
                        "rationale": "Balances heartbreak with forward motion and a memorable chorus line.",
                        "sections": [
                            {
                                "label": "verse",
                                "text": "你走以后 房间还留着旧光影\n安静的杯口 贴着没说完的曾经",
                            },
                            {
                                "label": "pre_chorus",
                                "text": "我差一点 又陷回那场大雨里\n却听见心跳提醒我别停",
                            },
                            {
                                "label": "chorus",
                                "text": "天亮以后 我会把眼泪唱成风景\n把遗憾折成翅膀 飞过这座城\n天亮以后 就算回忆还偶尔靠近\n我也会带着伤口 慢慢学会坚定",
                            },
                            {
                                "label": "bridge",
                                "text": "不是忘了你 才算真的清醒\n是我终于敢和昨天说暂停",
                            },
                            {"label": "outro", "text": "天亮以后 我会成为新的自己"},
                        ],
                    },
                    {
                        "title": "Keep the Dawn",
                        "hook": "I keep the dawn even when the night still knows your name.",
                        "rationale": "English fallback candidate with the same emotional contour.",
                        "sections": [
                            {"label": "verse", "text": "Your shadow lingers where the window meets the rain."},
                            {"label": "chorus", "text": "I keep the dawn even when the night still knows your name."},
                        ],
                    },
                ],
            }
        elif name == "ArrangementPlan":
            data = {
                "title": "天亮以后",
                "style": "Mandopop, emotive, modern piano pop",
                "prompt": "Emotive mandopop song with female vocal, warm piano, tight punchy drums, hopeful chorus lift, cinematic bridge.",
                "negative_tags": "screamo, muddy mix, harsh distortion",
                "tags": ["mandopop", "piano pop", "hopeful breakup", "female vocal"],
                "vocal_gender": "f",
                "style_weight": 0.7,
                "weirdness_constraint": 0.3,
                "audio_weight": 0.6,
                "sections": ["intro", "verse", "pre-chorus", "chorus", "verse", "chorus", "bridge", "final chorus", "outro"],
            }
        elif name == "ScoreDraft":
            data = {
                "title": "Keep the Dawn",
                "key": "A Major",
                "tempo_bpm": 96,
                "time_signature_numerator": 4,
                "time_signature_denominator": 4,
                "source_note": "Reference lead sheet generated from the creative brief.",
                "measures": [
                    {
                        "number": 1,
                        "section": "verse",
                        "chord": "A",
                        "notes": [
                            {"pitch": "A4", "duration_beats": 1, "lyric": "When"},
                            {"pitch": "C#5", "duration_beats": 1, "lyric": "the"},
                            {"pitch": "B4", "duration_beats": 1, "lyric": "night"},
                            {"pitch": "A4", "duration_beats": 1, "lyric": "breaks"},
                        ],
                    },
                    {
                        "number": 2,
                        "section": "verse",
                        "chord": "F#m",
                        "notes": [
                            {"pitch": "A4", "duration_beats": 1, "lyric": "I"},
                            {"pitch": "B4", "duration_beats": 1, "lyric": "still"},
                            {"pitch": "C#5", "duration_beats": 1, "lyric": "keep"},
                            {"pitch": "E5", "duration_beats": 1, "lyric": "you"},
                        ],
                    },
                    {
                        "number": 3,
                        "section": "pre_chorus",
                        "chord": "D",
                        "notes": [
                            {"pitch": "F#4", "duration_beats": 1, "lyric": "Soft"},
                            {"pitch": "A4", "duration_beats": 1, "lyric": "rain"},
                            {"pitch": "B4", "duration_beats": 1, "lyric": "on"},
                            {"pitch": "A4", "duration_beats": 1, "lyric": "glass"},
                        ],
                    },
                    {
                        "number": 4,
                        "section": "pre_chorus",
                        "chord": "E",
                        "notes": [
                            {"pitch": "G#4", "duration_beats": 1, "lyric": "pulls"},
                            {"pitch": "B4", "duration_beats": 1, "lyric": "me"},
                            {"pitch": "C#5", "duration_beats": 1, "lyric": "to"},
                            {"pitch": "B4", "duration_beats": 1, "lyric": "dawn"},
                        ],
                    },
                    {
                        "number": 5,
                        "section": "chorus",
                        "chord": "A",
                        "notes": [
                            {"pitch": "C#5", "duration_beats": 1, "lyric": "I"},
                            {"pitch": "E5", "duration_beats": 1, "lyric": "keep"},
                            {"pitch": "F#5", "duration_beats": 1, "lyric": "the"},
                            {"pitch": "E5", "duration_beats": 1, "lyric": "dawn"},
                        ],
                    },
                    {
                        "number": 6,
                        "section": "chorus",
                        "chord": "E",
                        "notes": [
                            {"pitch": "D5", "duration_beats": 1, "lyric": "even"},
                            {"pitch": "C#5", "duration_beats": 1, "lyric": "when"},
                            {"pitch": "B4", "duration_beats": 1, "lyric": "the"},
                            {"pitch": "A4", "duration_beats": 1, "lyric": "night"},
                        ],
                    },
                    {
                        "number": 7,
                        "section": "chorus",
                        "chord": "F#m7",
                        "notes": [
                            {"pitch": "A4", "duration_beats": 1, "lyric": "still"},
                            {"pitch": "B4", "duration_beats": 1, "lyric": "knows"},
                            {"pitch": "C#5", "duration_beats": 1, "lyric": "your"},
                            {"pitch": "E5", "duration_beats": 1, "lyric": "name"},
                        ],
                    },
                    {
                        "number": 8,
                        "section": "outro",
                        "chord": "D",
                        "notes": [
                            {"pitch": "D5", "duration_beats": 2, "lyric": "a-"},
                            {"pitch": "C#5", "duration_beats": 2, "lyric": "gain"},
                        ],
                    },
                ],
            }
        elif name == "PlanningDraft":
            plan = PlanningDraft(
                summary="A bittersweet but hopeful Mandopop concept with a cinematic chorus lift.",
                creative_brief="Lock the emotional direction before rendering: intimate verse, memorable chorus, clean piano-led core, and no unnecessary genre drift.",
                working_title="天亮以后",
                suggested_mode=SongMode.full_song,
                suggested_language="zh-CN",
                suggested_references=["Mandopop", "cinematic piano pop"],
                questions=[
                    PlanningQuestion(
                        key=PlanningQuestionKey.mode,
                        label="What should we make in this round?",
                        helper_text="This decides whether we spend budget on a full render or stay in a cheaper drafting step.",
                        recommended_option_id="mode-full",
                        options=[
                            PlanningOption(option_id="mode-full", label="Full Song", description="Generate a complete vocal song after confirmation.", value="full_song"),
                            PlanningOption(option_id="mode-inst", label="Instrumental", description="Focus on backing track only.", value="instrumental"),
                            PlanningOption(option_id="mode-lyrics", label="Lyrics First", description="Only output lyrics and planning, no audio render yet.", value="lyrics_only"),
                        ],
                    ),
                    PlanningQuestion(
                        key=PlanningQuestionKey.language,
                        label="Which language should lead the song?",
                        helper_text="Settling the language early keeps lyric and hook revisions cheap.",
                        recommended_option_id="lang-zh",
                        options=[
                            PlanningOption(option_id="lang-zh", label="中文", description="Keep it in Mandarin.", value="zh-CN"),
                            PlanningOption(option_id="lang-en", label="English", description="Switch to English lyrics.", value="en"),
                            PlanningOption(option_id="lang-mix", label="Mixed", description="Mostly Mandarin with a little English color.", value="zh-CN with light English phrases"),
                        ],
                    ),
                    PlanningQuestion(
                        key=PlanningQuestionKey.vocal,
                        label="What lead presence feels right?",
                        helper_text="Lead choice affects whether we should keep vocals, switch to instrumental, or simplify the brief.",
                        recommended_option_id="vocal-female",
                        options=[
                            PlanningOption(option_id="vocal-female", label="Female Lead", description="Clear, emotive female vocal energy.", value="female lead vocal"),
                            PlanningOption(option_id="vocal-male", label="Male Lead", description="Warm, reflective male vocal tone.", value="male lead vocal"),
                            PlanningOption(option_id="vocal-none", label="No Lead Vocal", description="Lean into an instrumental-first direction.", value="instrumental focus"),
                        ],
                    ),
                    PlanningQuestion(
                        key=PlanningQuestionKey.mood,
                        label="Which emotional center should we lock in?",
                        helper_text="Choosing one center point reduces the chance of an expensive but unfocused first render.",
                        recommended_option_id="mood-hopeful",
                        options=[
                            PlanningOption(option_id="mood-hopeful", label="Bittersweet Hope", description="Heartbreak with visible forward motion.", value="bittersweet and hopeful"),
                            PlanningOption(option_id="mood-melancholy", label="Quiet Melancholy", description="More inward, softer, and restrained.", value="melancholic and intimate"),
                            PlanningOption(option_id="mood-anthemic", label="Big Release", description="Larger emotional payoff in the chorus.", value="anthemic emotional release"),
                        ],
                    ),
                    PlanningQuestion(
                        key=PlanningQuestionKey.arrangement_focus,
                        label="What should carry the arrangement?",
                        helper_text="This is the most useful production choice to settle before we call Suno.",
                        recommended_option_id="arr-piano",
                        options=[
                            PlanningOption(option_id="arr-piano", label="Piano Core", description="Piano forward with supportive rhythm section.", value="piano-led arrangement"),
                            PlanningOption(option_id="arr-synth", label="Synth Lift", description="Modern pads and electronic textures.", value="synth-pop arrangement"),
                            PlanningOption(option_id="arr-band", label="Band Energy", description="Stronger drums, bass, and guitar support.", value="full band arrangement"),
                        ],
                    ),
                ],
                follow_up_prompt="Any extra references, title changes, or hook notes before we spend the render budget?",
            )
            data = plan.model_dump(mode="json")
        else:
            raise ValueError(f"Unsupported mock schema: {name}")

        return schema.model_validate(data)


class MockMusicProvider(MusicProvider):
    def render(
        self,
        *,
        arrangement: ArrangementPlan,
        lyrics_text: str | None,
        mode: SongMode,
        callback_url: str | None,
        wait_for_completion: bool,
    ) -> RenderResult:
        task_id = f"mock-task-{uuid4()}"
        title_suffix = "Instrumental" if mode == SongMode.instrumental else "Full Song"
        artifact = RenderArtifact(
            audio_id=f"mock-audio-{uuid4()}",
            title=f"{arrangement.title} ({title_suffix})",
            audio_url=f"https://example.test/audio/{task_id}.mp3",
            stream_url=f"https://example.test/stream/{task_id}",
            image_url="https://example.test/cover/mock.jpg",
            duration_seconds=165.0,
            prompt=arrangement.prompt,
            tags=", ".join(arrangement.tags),
        )
        return RenderResult(
            task_id=task_id,
            status=RenderStatus.success,
            artifacts=[artifact],
            raw_response={"mock": True, "mode": mode.value},
        )

    def get_render_status(self, task_id: str) -> RenderResult:
        artifact = RenderArtifact(
            audio_id=f"mock-audio-{task_id}",
            title="Mock Render",
            audio_url=f"https://example.test/audio/{task_id}.mp3",
            stream_url=f"https://example.test/stream/{task_id}",
            duration_seconds=165.0,
        )
        return RenderResult(task_id=task_id, status=RenderStatus.success, artifacts=[artifact], raw_response={"mock": True})

    def replace_section(
        self,
        *,
        task_id: str,
        audio_id: str,
        arrangement: ArrangementPlan,
        infill_start_seconds: float,
        infill_end_seconds: float,
        callback_url: str | None,
    ) -> RenderResult:
        artifact = RenderArtifact(
            audio_id=audio_id,
            title=f"{arrangement.title} (Revised)",
            audio_url=f"https://example.test/audio/{task_id}-revised.mp3",
            stream_url=f"https://example.test/stream/{task_id}-revised",
            duration_seconds=165.0,
            prompt=arrangement.prompt,
            tags=", ".join(arrangement.tags),
        )
        return RenderResult(
            task_id=f"{task_id}-revised",
            status=RenderStatus.success,
            artifacts=[artifact],
            raw_response={
                "mock": True,
                "replaced_range": [infill_start_seconds, infill_end_seconds],
            },
        )

    def extend_track(
        self,
        *,
        audio_id: str,
        arrangement: ArrangementPlan,
        continue_at_seconds: float,
        callback_url: str | None,
        wait_for_completion: bool,
    ) -> RenderResult:
        task_id = f"mock-extend-{uuid4()}"
        artifact = RenderArtifact(
            audio_id=audio_id,
            title=f"{arrangement.title} (Extended)",
            audio_url=f"https://example.test/audio/{task_id}.mp3",
            stream_url=f"https://example.test/stream/{task_id}",
            duration_seconds=225.0,
            prompt=arrangement.prompt,
            tags=", ".join(arrangement.tags),
        )
        return RenderResult(
            task_id=task_id,
            status=RenderStatus.success,
            artifacts=[artifact],
            raw_response={
                "mock": True,
                "continue_at_seconds": continue_at_seconds,
            },
        )
