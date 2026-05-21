from xml.etree import ElementTree

from music_agent.models import ScoreDraft, ScoreMeasure, ScoreNote, SongSection
from music_agent.score_export import render_musicxml


def test_render_musicxml_exports_structure_and_harmony() -> None:
    score = ScoreDraft(
        title="Northbound",
        key="D Major",
        tempo_bpm=108,
        time_signature_numerator=4,
        time_signature_denominator=4,
        measures=[
            ScoreMeasure(
                number=1,
                section=SongSection.verse,
                chord="D",
                notes=[
                    ScoreNote(pitch="D4", duration_beats=1, lyric="Hold"),
                    ScoreNote(pitch="F#4", duration_beats=1, lyric="on"),
                    ScoreNote(pitch="A4", duration_beats=2, lyric="tight"),
                ],
            ),
            ScoreMeasure(
                number=2,
                section=SongSection.chorus,
                chord="Gmaj7",
                notes=[
                    ScoreNote(pitch="B4", duration_beats=1),
                    ScoreNote(pitch="A4", duration_beats=1),
                    ScoreNote(pitch=None, duration_beats=2),
                ],
            ),
        ],
    )

    xml_text = render_musicxml(score)

    assert "<!DOCTYPE score-partwise" in xml_text
    assert "<work-title>Northbound</work-title>" in xml_text
    assert 'kind text="Gmaj7"' in xml_text
    assert "<root-step>G</root-step>" in xml_text
    assert "<lyric>" in xml_text

    root = ElementTree.fromstring(xml_text.split("\n", 2)[2])
    measures = root.findall(".//measure")
    assert len(measures) == 2
