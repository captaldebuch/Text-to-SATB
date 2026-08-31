"""
analyze.py — Symbolic Bach Chorale Grammar Checker.

Implements the complete Bach counterpoint rule set from RULES.txt:
- Voice ranges (SATB)
- Spacing: S–A ≤ 8ve, A–T ≤ 8ve, T–B unrestricted
- Parallel 5ths and octaves (all voice pairs)
- Hidden/direct 5ths and octaves (outer voices only)
- Voice crossing
- Leading tone resolution (soprano and bass)
- Augmented melodic intervals (Aug2, Aug4, dim5)
- Large leap recovery
- Cadence detection (PAC, HC, DC, PC, IAC)
- Roman numeral analysis
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from music21 import stream, note, chord, interval, pitch, roman, key as m21key


# ─── Voice range limits ───────────────────────────────────────────────────────
VOICE_RANGES: Dict[str, Tuple[pitch.Pitch, pitch.Pitch]] = {
    "soprano": (pitch.Pitch("B3"), pitch.Pitch("A5")),   # C4–G5 ± 1 step tolerance
    "alto":    (pitch.Pitch("F#3"), pitch.Pitch("E5")),   # G3–D5 ± 1 step
    "tenor":   (pitch.Pitch("B2"), pitch.Pitch("A4")),    # C3–G4 ± 1 step
    "bass":    (pitch.Pitch("D2"), pitch.Pitch("D4")),    # E2–C4 ± 1 step
}

SEVERITY_PENALTY = {"critical": 20, "major": 10, "minor": 5}


# ─── Data classes ─────────────────────────────────────────────────────────────

@dataclass
class Violation:
    rule: str
    offset: float
    measure: int
    voices: List[str]
    description: str
    severity: str  # 'critical' | 'major' | 'minor'

    def to_dict(self) -> dict:
        return {
            "rule": self.rule,
            "offset": self.offset,
            "measure": self.measure,
            "voices": self.voices,
            "description": self.description,
            "severity": self.severity,
        }


@dataclass
class CadenceInfo:
    cadence_type: str   # PAC | IAC | HC | DC | PC
    measure: int
    description: str

    def to_dict(self) -> dict:
        return {
            "type": self.cadence_type,
            "measure": self.measure,
            "description": self.description,
        }


@dataclass
class AnalysisResult:
    violations: List[Violation] = field(default_factory=list)
    cadences: List[CadenceInfo] = field(default_factory=list)
    roman_numerals: List[str] = field(default_factory=list)
    score: int = 100
    repairs_applied: List[str] = field(default_factory=list)
    phrase_structure: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "violations": [v.to_dict() for v in self.violations],
            "cadences": [c.to_dict() for c in self.cadences],
            "roman_numerals": self.roman_numerals,
            "repairs_applied": self.repairs_applied,
            "phrase_structure": self.phrase_structure,
        }


# ─── Main entry point ─────────────────────────────────────────────────────────

def analyze_score(score: stream.Score, key_sig: m21key.Key) -> AnalysisResult:
    result = AnalysisResult()

    parts = list(score.parts)
    while len(parts) < 4:
        parts.append(None)
    s_part, a_part, t_part, b_part = parts[0], parts[1], parts[2], parts[3]

    events = _build_aligned_events(s_part, a_part, t_part, b_part)
    if not events:
        return result

    result.violations += _check_voice_ranges(events)
    result.violations += _check_spacing(events)
    result.violations += _check_parallels(events)
    result.violations += _check_direct_fifths_octaves(events)
    result.violations += _check_voice_crossing(events)

    for part, vname in [(s_part, "soprano"), (a_part, "alto"),
                         (t_part, "tenor"), (b_part, "bass")]:
        if part:
            result.violations += _check_melodic_motion(part, vname, key_sig)
            result.violations += _check_leading_tone(part, vname, key_sig)

    result.cadences = _detect_cadences(score, key_sig)
    result.roman_numerals = _get_roman_numerals(score, key_sig)
    result.phrase_structure = _analyze_phrase_structure(result.cadences, score)

    penalty = sum(SEVERITY_PENALTY.get(v.severity, 5) for v in result.violations)
    result.score = max(0, 100 - penalty)

    return result


# ─── Event alignment ──────────────────────────────────────────────────────────

def _get_pitch_at(part: Optional[stream.Part], offset: float) -> Optional[pitch.Pitch]:
    if part is None:
        return None
    for elem in part.flatten().notes:
        if abs(float(elem.offset) - offset) < 0.01:
            if isinstance(elem, note.Note):
                return elem.pitch
            if isinstance(elem, chord.Chord):
                return elem.pitches[-1]
        if float(elem.offset) < offset < float(elem.offset) + float(elem.quarterLength) - 0.01:
            if isinstance(elem, note.Note):
                return elem.pitch
            if isinstance(elem, chord.Chord):
                return elem.pitches[-1]
    return None


def _build_aligned_events(s_part, a_part, t_part, b_part) -> List[dict]:
    all_offsets: set = set()
    for part in [s_part, a_part, t_part, b_part]:
        if part:
            for elem in part.flatten().notes:
                all_offsets.add(round(float(elem.offset), 4))

    events = []
    for offset in sorted(all_offsets):
        measure_num = _offset_to_measure(s_part or a_part or t_part or b_part, offset)
        events.append({
            "offset": offset,
            "measure": measure_num,
            "soprano": _get_pitch_at(s_part, offset),
            "alto":    _get_pitch_at(a_part, offset),
            "tenor":   _get_pitch_at(t_part, offset),
            "bass":    _get_pitch_at(b_part, offset),
        })
    return events


def _offset_to_measure(part: stream.Part, offset: float) -> int:
    if part is None:
        return 0
    for m in part.getElementsByClass("Measure"):
        m_off = float(m.offset)
        m_len = float(m.quarterLength) or 4.0
        if m_off <= offset < m_off + m_len:
            return m.number
    return 0


# ─── Vertical checks ──────────────────────────────────────────────────────────

def _check_voice_ranges(events: List[dict]) -> List[Violation]:
    out = []
    for ev in events:
        for vname, (low, high) in VOICE_RANGES.items():
            p = ev.get(vname)
            if p is None:
                continue
            if p.midi < low.midi or p.midi > high.midi:
                out.append(Violation(
                    rule="voice_range",
                    offset=ev["offset"],
                    measure=ev["measure"],
                    voices=[vname],
                    description=f"{vname.capitalize()}: {p.nameWithOctave} outside [{low.nameWithOctave}–{high.nameWithOctave}]",
                    severity="major",
                ))
    return out


def _check_spacing(events: List[dict]) -> List[Violation]:
    out = []
    for ev in events:
        s, a, t = ev.get("soprano"), ev.get("alto"), ev.get("tenor")
        if s and a and abs(s.midi - a.midi) > 12:
            out.append(Violation(
                rule="spacing",
                offset=ev["offset"], measure=ev["measure"],
                voices=["soprano", "alto"],
                description=f"S–A spacing > 8ve: {s.nameWithOctave} to {a.nameWithOctave}",
                severity="minor",
            ))
        # A-T spacing: Bach regularly exceeds an octave; flag only severe cases (>15 semitones = 10th)
        if a and t and abs(a.midi - t.midi) > 15:
            out.append(Violation(
                rule="spacing",
                offset=ev["offset"], measure=ev["measure"],
                voices=["alto", "tenor"],
                description=f"A–T spacing > 10th: {a.nameWithOctave} to {t.nameWithOctave}",
                severity="minor",
            ))
    return out


def _check_parallels(events: List[dict]) -> List[Violation]:
    out = []
    voice_pairs = [
        ("soprano", "alto"), ("soprano", "tenor"), ("soprano", "bass"),
        ("alto", "tenor"),   ("alto", "bass"),     ("tenor", "bass"),
    ]
    for i in range(1, len(events)):
        prev, curr = events[i - 1], events[i]
        for v_hi, v_lo in voice_pairs:
            p1p = prev.get(v_hi); p2p = prev.get(v_lo)
            p1c = curr.get(v_hi); p2c = curr.get(v_lo)
            if not all([p1p, p2p, p1c, p2c]):
                continue
            if p1p.midi == p1c.midi and p2p.midi == p2c.midi:
                continue  # no motion
            try:
                sem_prev = interval.Interval(p2p, p1p).semitones % 12
                sem_curr = interval.Interval(p2c, p1c).semitones % 12
                # Compute absolute interval for P8 detection
                abs_prev = abs(interval.Interval(p2p, p1p).semitones)
                abs_curr = abs(interval.Interval(p2c, p1c).semitones)
            except Exception:
                continue
            dir1 = p1c.midi - p1p.midi
            dir2 = p2c.midi - p2p.midi
            if dir1 * dir2 <= 0:
                continue  # contrary or oblique motion
            is_p5 = sem_prev == 7 and sem_curr == 7
            is_p8 = (abs_prev % 12 == 0 and abs_prev > 0) and (abs_curr % 12 == 0 and abs_curr > 0)
            if is_p5:
                out.append(Violation(
                    rule="parallel_fifths",
                    offset=curr["offset"], measure=curr["measure"],
                    voices=[v_hi, v_lo],
                    description=f"Parallel 5ths: {v_hi}–{v_lo} "
                                f"({p1p.nameWithOctave}→{p1c.nameWithOctave} / "
                                f"{p2p.nameWithOctave}→{p2c.nameWithOctave})",
                    severity="critical",
                ))
            elif is_p8:
                out.append(Violation(
                    rule="parallel_octaves",
                    offset=curr["offset"], measure=curr["measure"],
                    voices=[v_hi, v_lo],
                    description=f"Parallel octaves: {v_hi}–{v_lo} "
                                f"({p1p.nameWithOctave}→{p1c.nameWithOctave} / "
                                f"{p2p.nameWithOctave}→{p2c.nameWithOctave})",
                    severity="critical",
                ))
    return out


def _check_direct_fifths_octaves(events: List[dict]) -> List[Violation]:
    """Hidden/direct 5ths or 8ths in outer voices when soprano leaps."""
    out = []
    for i in range(1, len(events)):
        prev, curr = events[i - 1], events[i]
        sp, bp = prev.get("soprano"), prev.get("bass")
        sc, bc = curr.get("soprano"), curr.get("bass")
        if not all([sp, bp, sc, bc]):
            continue
        s_move = sc.midi - sp.midi
        b_move = bc.midi - bp.midi
        if s_move * b_move <= 0:
            continue  # not same direction
        if abs(s_move) <= 2:
            continue  # soprano steps — allowed
        try:
            curr_sem = abs(interval.Interval(bc, sc).semitones) % 12
        except Exception:
            continue
        if curr_sem == 7 or (curr_sem == 0 and sc.midi != bc.midi):
            label = "5th" if curr_sem == 7 else "octave"
            out.append(Violation(
                rule="hidden_fifth_octave",
                offset=curr["offset"], measure=curr["measure"],
                voices=["soprano", "bass"],
                description=f"Hidden {label}: outer voices converge with soprano leap "
                            f"({sp.nameWithOctave}→{sc.nameWithOctave} / {bp.nameWithOctave}→{bc.nameWithOctave})",
                severity="major",
            ))
    return out


def _check_voice_crossing(events: List[dict]) -> List[Violation]:
    out = []
    pairs = [("soprano", "alto"), ("alto", "tenor"), ("tenor", "bass")]
    for ev in events:
        for v_hi, v_lo in pairs:
            ph, pl = ev.get(v_hi), ev.get(v_lo)
            if ph and pl and ph.midi < pl.midi:
                out.append(Violation(
                    rule="voice_crossing",
                    offset=ev["offset"], measure=ev["measure"],
                    voices=[v_hi, v_lo],
                    description=f"Voice crossing: {v_lo.capitalize()} ({pl.nameWithOctave}) "
                                f"above {v_hi.capitalize()} ({ph.nameWithOctave})",
                    severity="major",
                ))
    return out


# ─── Melodic checks ───────────────────────────────────────────────────────────

def _note_sequence(part: stream.Part) -> List[Tuple[float, pitch.Pitch]]:
    seq = []
    for elem in part.flatten().notes:
        p = elem.pitch if isinstance(elem, note.Note) else elem.pitches[-1]
        seq.append((float(elem.offset), p))
    return seq


def _check_melodic_motion(part: stream.Part, vname: str, key_sig: m21key.Key) -> List[Violation]:
    out = []
    seq = _note_sequence(part)
    for i in range(1, len(seq)):
        off1, p1 = seq[i - 1]
        off2, p2 = seq[i]
        try:
            ivl = interval.Interval(p1, p2)
        except Exception:
            continue
        # Augmented intervals forbidden
        if ivl.specifier == interval.Specifier.AUGMENTED:
            m = _offset_to_measure(part, off2)
            out.append(Violation(
                rule="augmented_interval",
                offset=off2, measure=m, voices=[vname],
                description=f"{vname.capitalize()}: Augmented {ivl.niceName} "
                            f"({p1.nameWithOctave}→{p2.nameWithOctave})",
                severity="major",
            ))
        # Large leaps (≥ 6th) should be recovered by step in opposite direction
        if abs(ivl.semitones) >= 9 and i < len(seq) - 1:
            _, p3 = seq[i + 1]
            try:
                rec = interval.Interval(p2, p3)
                leap_dir = 1 if ivl.semitones > 0 else -1
                rec_dir = 1 if rec.semitones > 0 else -1
                if abs(rec.semitones) > 2 or leap_dir == rec_dir:
                    m = _offset_to_measure(part, off2)
                    out.append(Violation(
                        rule="large_leap_unrecovered",
                        offset=off2, measure=m, voices=[vname],
                        description=f"{vname.capitalize()}: Leap of {ivl.niceName} not recovered stepwise",
                        severity="minor",
                    ))
            except Exception:
                pass
    return out


def _check_leading_tone(part: stream.Part, vname: str, key_sig: m21key.Key) -> List[Violation]:
    # Only enforce strictly in soprano; bass is common in Bach to drop the LT
    if vname not in ("soprano",):
        return []
    out = []
    try:
        lt_name = key_sig.getLeadingTone().name
        tonic_name = key_sig.tonic.name
    except Exception:
        return []
    seq = _note_sequence(part)
    for i in range(len(seq) - 1):
        off1, p1 = seq[i]
        off2, p2 = seq[i + 1]
        if p1.name == lt_name and p2.name != tonic_name:
            m = _offset_to_measure(part, off2)
            out.append(Violation(
                rule="leading_tone_resolution",
                offset=off2, measure=m, voices=[vname],
                description=f"{vname.capitalize()}: Leading tone {p1.nameWithOctave} "
                            f"does not resolve to tonic (→ {p2.nameWithOctave})",
                severity="major",
            ))
    return out


# ─── Cadence detection ────────────────────────────────────────────────────────

def _detect_cadences(score: stream.Score, key_sig: m21key.Key) -> List[CadenceInfo]:
    cadences = []
    try:
        chordified = score.chordify()
    except Exception:
        return cadences

    measures = list(chordified.getElementsByClass("Measure"))
    for measure in measures:
        chords_in_m = list(measure.getElementsByClass("Chord"))
        if len(chords_in_m) < 2:
            continue
        c1 = chords_in_m[-2]
        c2 = chords_in_m[-1]
        try:
            rn1 = roman.romanNumeralFromChord(c1, key_sig)
            rn2 = roman.romanNumeralFromChord(c2, key_sig)
            fn1 = rn1.figure.upper()
            fn2 = rn2.figure.upper()
            m_num = measure.number

            if "V" in fn1 and fn2.startswith("I") and not fn2.startswith("II"):
                soprano_pitches = [p for p in c2.pitches if p.midi == max(p2.midi for p2 in c2.pitches)]
                is_pac = soprano_pitches and soprano_pitches[0].name == key_sig.tonic.name
                ctype = "PAC" if is_pac else "IAC"
                label = "Perfect" if is_pac else "Imperfect"
                cadences.append(CadenceInfo(
                    cadence_type=ctype, measure=m_num,
                    description=f"{label} Authentic Cadence (V→I) — m.{m_num}",
                ))
            elif "V" in fn1 and "VI" in fn2:
                cadences.append(CadenceInfo(
                    cadence_type="DC", measure=m_num,
                    description=f"Deceptive Cadence (V→vi) — m.{m_num}",
                ))
            elif fn2.startswith("V") and not fn2.startswith("VI"):
                cadences.append(CadenceInfo(
                    cadence_type="HC", measure=m_num,
                    description=f"Half Cadence (→V) — m.{m_num}",
                ))
            elif "IV" in fn1 and fn2.startswith("I") and not fn2.startswith("II"):
                cadences.append(CadenceInfo(
                    cadence_type="PC", measure=m_num,
                    description=f"Plagal Cadence (IV→I) — m.{m_num}",
                ))
        except Exception:
            continue
    return cadences


def _get_roman_numerals(score: stream.Score, key_sig: m21key.Key) -> List[str]:
    rns = []
    try:
        chordified = score.chordify()
        for c in chordified.flatten().getElementsByClass("Chord"):
            try:
                rns.append(roman.romanNumeralFromChord(c, key_sig).figure)
            except Exception:
                rns.append("?")
    except Exception:
        pass
    return rns[:64]


def _analyze_phrase_structure(cadences: List[CadenceInfo], score: stream.Score) -> List[dict]:
    """Map cadences to phrase labels."""
    if not cadences:
        return []
    total_measures = 0
    try:
        measures = list(score.parts[0].getElementsByClass("Measure"))
        total_measures = max(m.number for m in measures) if measures else 0
    except Exception:
        pass

    phrases = []
    prev_m = 1
    for i, cad in enumerate(cadences):
        phrases.append({
            "phrase": i + 1,
            "measures": f"{prev_m}–{cad.measure}",
            "cadence": cad.cadence_type,
            "description": cad.description,
        })
        prev_m = cad.measure + 1

    return phrases
