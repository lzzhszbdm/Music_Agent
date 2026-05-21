from __future__ import annotations

import re
from xml.dom import minidom
from xml.etree.ElementTree import Element, SubElement, tostring

from music_agent.models import ScoreDraft, ScoreMeasure, ScoreNote


_MUSICXML_DOCTYPE = (
    '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
    '"http://www.musicxml.org/dtds/partwise.dtd">'
)
_KEY_FIFTHS = {
    "cb major": -7,
    "gb major": -6,
    "db major": -5,
    "ab major": -4,
    "eb major": -3,
    "bb major": -2,
    "f major": -1,
    "c major": 0,
    "g major": 1,
    "d major": 2,
    "a major": 3,
    "e major": 4,
    "b major": 5,
    "f# major": 6,
    "c# major": 7,
    "ab minor": -7,
    "eb minor": -6,
    "bb minor": -5,
    "f minor": -4,
    "c minor": -3,
    "g minor": -2,
    "d minor": -1,
    "a minor": 0,
    "e minor": 1,
    "b minor": 2,
    "f# minor": 3,
    "c# minor": 4,
    "g# minor": 5,
    "d# minor": 6,
    "a# minor": 7,
}
_TYPE_BY_QUARTER_LENGTH = {
    0.25: ("16th", 0),
    0.5: ("eighth", 0),
    0.75: ("eighth", 1),
    1.0: ("quarter", 0),
    1.5: ("quarter", 1),
    2.0: ("half", 0),
    3.0: ("half", 1),
    4.0: ("whole", 0),
    6.0: ("whole", 1),
}


def render_musicxml(score: ScoreDraft) -> str:
    root = Element("score-partwise", version="4.0")

    work = SubElement(root, "work")
    SubElement(work, "work-title").text = score.title

    identification = SubElement(root, "identification")
    encoding = SubElement(identification, "encoding")
    SubElement(encoding, "software").text = "Music Agent MVP"

    part_list = SubElement(root, "part-list")
    score_part = SubElement(part_list, "score-part", id="P1")
    SubElement(score_part, "part-name").text = "Lead"

    part = SubElement(root, "part", id="P1")
    previous_section: str | None = None

    for index, measure in enumerate(score.measures, start=1):
        measure_el = SubElement(part, "measure", number=str(measure.number or index))
        if index == 1:
            _append_score_attributes(measure_el, score)
            _append_tempo(measure_el, score.tempo_bpm)
            _append_words(measure_el, score.source_note)

        section_label = _section_label(measure)
        if section_label and section_label != previous_section:
            _append_words(measure_el, section_label)
            previous_section = section_label

        if measure.chord:
            _append_harmony(measure_el, measure.chord)

        notes = measure.notes or [ScoreNote(pitch=None, duration_beats=float(score.time_signature_numerator))]
        for note in notes:
            _append_note(measure_el, note, beat_unit=score.time_signature_denominator)

    xml_bytes = tostring(root, encoding="utf-8")
    pretty = minidom.parseString(xml_bytes).toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    lines = [line for line in pretty.splitlines() if line.strip()]
    return "\n".join([lines[0], _MUSICXML_DOCTYPE, *lines[1:]]) + "\n"


def _append_score_attributes(measure_el: Element, score: ScoreDraft) -> None:
    attributes = SubElement(measure_el, "attributes")
    SubElement(attributes, "divisions").text = "4"

    key = SubElement(attributes, "key")
    SubElement(key, "fifths").text = str(_key_fifths(score.key))
    SubElement(key, "mode").text = _key_mode(score.key)

    time = SubElement(attributes, "time")
    SubElement(time, "beats").text = str(score.time_signature_numerator)
    SubElement(time, "beat-type").text = str(score.time_signature_denominator)

    clef = SubElement(attributes, "clef")
    SubElement(clef, "sign").text = "G"
    SubElement(clef, "line").text = "2"


def _append_tempo(measure_el: Element, tempo_bpm: int) -> None:
    direction = SubElement(measure_el, "direction", placement="above")
    direction_type = SubElement(direction, "direction-type")
    metronome = SubElement(direction_type, "metronome")
    SubElement(metronome, "beat-unit").text = "quarter"
    SubElement(metronome, "per-minute").text = str(tempo_bpm)
    sound = SubElement(direction, "sound")
    sound.set("tempo", str(tempo_bpm))


def _append_words(measure_el: Element, text: str) -> None:
    direction = SubElement(measure_el, "direction", placement="above")
    direction_type = SubElement(direction, "direction-type")
    words = SubElement(direction_type, "words")
    words.text = text


def _append_harmony(measure_el: Element, chord_symbol: str) -> None:
    parsed = _parse_chord(chord_symbol)
    harmony = SubElement(measure_el, "harmony")
    root = SubElement(harmony, "root")
    SubElement(root, "root-step").text = parsed["step"]
    if parsed["alter"] is not None:
        SubElement(root, "root-alter").text = str(parsed["alter"])

    kind = SubElement(harmony, "kind")
    kind.set("text", chord_symbol)
    kind.text = parsed["kind"]


def _append_note(measure_el: Element, note: ScoreNote, *, beat_unit: int) -> None:
    note_el = SubElement(measure_el, "note")
    quarter_length = note.duration_beats * (4 / beat_unit)
    duration_divisions = max(1, int(round(quarter_length * 4)))

    pitch = _parse_pitch((note.pitch or "").strip())
    if pitch is None:
        SubElement(note_el, "rest")
    else:
        pitch_el = SubElement(note_el, "pitch")
        SubElement(pitch_el, "step").text = pitch["step"]
        if pitch["alter"] is not None:
            SubElement(pitch_el, "alter").text = str(pitch["alter"])
        SubElement(pitch_el, "octave").text = str(pitch["octave"])

    SubElement(note_el, "duration").text = str(duration_divisions)

    note_type, dots = _note_type_for_quarter_length(quarter_length)
    SubElement(note_el, "type").text = note_type
    for _ in range(dots):
        SubElement(note_el, "dot")

    lyric_text = (note.lyric or "").strip()
    if lyric_text:
        lyric = SubElement(note_el, "lyric")
        SubElement(lyric, "text").text = lyric_text


def _parse_pitch(pitch_text: str) -> dict[str, int | str | None] | None:
    if not pitch_text:
        return None

    match = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d+)", pitch_text)
    if not match:
        return None

    accidental = match.group(2)
    return {
        "step": match.group(1).upper(),
        "alter": 1 if accidental == "#" else (-1 if accidental == "b" else None),
        "octave": int(match.group(3)),
    }


def _parse_chord(chord_symbol: str) -> dict[str, int | str | None]:
    match = re.fullmatch(r"([A-Ga-g])([#b]?)(.*)", chord_symbol.strip())
    if not match:
        return {"step": "C", "alter": None, "kind": "other"}

    suffix = match.group(3).strip()
    normalized = suffix.lower()

    if normalized in {"", "maj", "major"}:
        kind = "major"
    elif normalized in {"m", "min", "minor"}:
        kind = "minor"
    elif normalized in {"7", "dom7"}:
        kind = "dominant"
    elif normalized in {"maj7", "major7"}:
        kind = "major-seventh"
    elif normalized in {"m7", "min7", "minor7"}:
        kind = "minor-seventh"
    elif normalized.startswith("dim"):
        kind = "diminished"
    elif normalized.startswith("aug") or "+" in normalized:
        kind = "augmented"
    else:
        kind = "other"

    accidental = match.group(2)
    return {
        "step": match.group(1).upper(),
        "alter": 1 if accidental == "#" else (-1 if accidental == "b" else None),
        "kind": kind,
    }


def _note_type_for_quarter_length(quarter_length: float) -> tuple[str, int]:
    rounded = round(quarter_length * 4) / 4
    if rounded in _TYPE_BY_QUARTER_LENGTH:
        return _TYPE_BY_QUARTER_LENGTH[rounded]
    closest = min(_TYPE_BY_QUARTER_LENGTH, key=lambda candidate: abs(candidate - rounded))
    return _TYPE_BY_QUARTER_LENGTH[closest]


def _key_fifths(key_name: str) -> int:
    return _KEY_FIFTHS.get((key_name or "C Major").strip().lower(), 0)


def _key_mode(key_name: str) -> str:
    lowered = (key_name or "C Major").strip().lower()
    if lowered.endswith("minor"):
        return "minor"
    return "major"


def _section_label(measure: ScoreMeasure) -> str | None:
    if measure.section is None:
        return None
    return measure.section.value.replace("_", " ").title()
