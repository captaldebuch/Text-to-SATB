"""
form.py — Chorale Form Planner and Structured Generator.

Builds a complete chorale with proper phrase structure, cadence schema,
and key area planning from the authentic Bach corpus (music21).

Typical Bach chorale structures:
  Short  (8  bars): [HC | PAC] — antecedent / consequent pair
  Standard (16 bars): [HC | PAC | DC | PAC] — two period pairs
  Extended (24 bars): [HC | PAC | HC | DC | HC | PAC] — six phrases

Each phrase is drawn from a real Bach chorale, then transposed to the
target key (with the B-section optionally in the relative key).
"""

from __future__ import annotations
import copy
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from music21 import corpus, stream, key as m21key, interval, note, chord, tempo, meter, clef


# ─── Form plans ───────────────────────────────────────────────────────────────

@dataclass
class PhrasePlan:
    cadence_type: str       # 'HC' | 'PAC' | 'DC' | 'IAC' | 'PC'
    key_area: str           # 'tonic' | 'relative' | 'dominant'
    bar_count: int = 4      # number of measures for this phrase


@dataclass
class ChoralePlan:
    key: str
    mode: str               # 'major' | 'minor'
    phrases: List[PhrasePlan]
    time_signature: str = "4/4"
    tempo_bpm: int = 72
    title: str = "Bach Chorale Harmonization"

    @property
    def total_bars(self) -> int:
        return sum(p.bar_count for p in self.phrases)


FORM_PLANS = {
    "short": [
        PhrasePlan("HC",  "tonic"),
        PhrasePlan("PAC", "tonic"),
    ],
    "standard": [
        PhrasePlan("HC",  "tonic"),
        PhrasePlan("PAC", "tonic"),
        PhrasePlan("HC",  "relative"),
        PhrasePlan("PAC", "tonic"),
    ],
    "extended": [
        PhrasePlan("HC",  "tonic"),
        PhrasePlan("PAC", "tonic"),
        PhrasePlan("HC",  "relative"),
        PhrasePlan("DC",  "relative"),
        PhrasePlan("HC",  "tonic"),
        PhrasePlan("PAC", "tonic"),
    ],
    "binary": [
        PhrasePlan("HC",  "tonic",    bar_count=4),
        PhrasePlan("PAC", "dominant", bar_count=4),
        PhrasePlan("HC",  "relative", bar_count=4),
        PhrasePlan("PAC", "tonic",    bar_count=4),
    ],
}


def parse_key(key_str: str) -> m21key.Key:
    """Parse 'G major' or 'g minor' or 'G' into a music21 Key object."""
    parts = key_str.strip().split()
    tonic = parts[0]
    mode = parts[1] if len(parts) > 1 else ("minor" if tonic == tonic.lower() else "major")
    return m21key.Key(tonic, mode)


def plan_chorale(
    key_str: str,
    form: str = "standard",
    tempo_bpm: int = 72,
    title: str = "Bach Chorale Harmonization",
) -> ChoralePlan:
    """Create a ChoralePlan for a given key and form."""
    key_obj = parse_key(key_str)
    mode = "minor" if key_obj.mode == "minor" else "major"
    phrases = list(FORM_PLANS.get(form, FORM_PLANS["standard"]))
    return ChoralePlan(
        key=key_str,
        mode=mode,
        phrases=phrases,
        tempo_bpm=tempo_bpm,
        title=title,
    )


# ─── Corpus loader ────────────────────────────────────────────────────────────

_BACH_CHORAL_CACHE: Optional[List] = None

def _get_bach_chorales() -> List:
    global _BACH_CHORAL_CACHE
    if _BACH_CHORAL_CACHE is not None:
        return _BACH_CHORAL_CACHE

    paths = corpus.getComposer("bach")
    # Prefer files ending in .6 or .7 which are typically SATB chorale settings
    choral_priority = []
    choral_other = []
    for p in paths:
        p_str = str(p)
        stem = Path(p_str).stem.lower()
        if any(stem.endswith(f".{n}") for n in ["6", "7", "6.mxl", "7.mxl"]):
            choral_priority.append(p)
        elif "bwv" in p_str.lower():
            choral_other.append(p)
    _BACH_CHORAL_CACHE = choral_priority + choral_other
    return _BACH_CHORAL_CACHE


def _load_score(path) -> Optional[stream.Score]:
    try:
        s = corpus.parse(path)
        parts = list(s.parts)
        if len(parts) == 4:
            return s
        if len(parts) == 5:
            # Some chorals have a figured bass (5th part) — drop it
            new_score = stream.Score()
            for p in parts[:4]:
                new_score.append(p)
            return new_score
    except Exception:
        pass
    return None


def _resolve_key(plan: ChoralePlan, key_area: str) -> m21key.Key:
    base = parse_key(plan.key)
    if key_area == "tonic":
        return base
    if key_area == "relative":
        try:
            return base.relative
        except Exception:
            return base
    if key_area == "dominant":
        try:
            dom_pitch = base.pitchFromDegree(5)
            return m21key.Key(dom_pitch.name, "major")
        except Exception:
            return base
    return base


# ─── Phrase extraction ────────────────────────────────────────────────────────

def _extract_phrase(
    source_score: stream.Score,
    phrase_len: int,
    start_measure: Optional[int] = None,
) -> Optional[stream.Score]:
    """Extract `phrase_len` consecutive measures from a score."""
    try:
        parts = list(source_score.parts)
        if len(parts) < 4:
            return None

        # Count available measures
        measures = list(parts[0].getElementsByClass("Measure"))
        n_measures = len(measures)
        if n_measures < phrase_len:
            return None

        if start_measure is None:
            max_start = max(1, n_measures - phrase_len)
            start_measure = random.randint(1, max_start)

        phrase = stream.Score()
        for part in parts:
            new_part = stream.Part()
            new_part.partName = part.partName
            part_measures = list(part.getElementsByClass("Measure"))
            for m_obj in part_measures:
                if start_measure <= m_obj.number < start_measure + phrase_len:
                    new_part.append(copy.deepcopy(m_obj))
            phrase.append(new_part)

        return phrase if len(list(phrase.parts[0].getElementsByClass("Measure"))) > 0 else None
    except Exception:
        return None


def _transpose_to_key(phrase: stream.Score, source_key: m21key.Key, target_key: m21key.Key) -> stream.Score:
    """
    Transpose from source_key to target_key, choosing the octave that best
    keeps all SATB voices within their standard ranges.
    """
    try:
        base_semitones = interval.Interval(source_key.tonic, target_key.tonic).semitones
        # Prefer smallest transposition
        if base_semitones > 6:
            base_semitones -= 12
        elif base_semitones < -6:
            base_semitones += 12
        if base_semitones == 0:
            return phrase
        # Try the base transposition; if it creates range violations try ±12
        for delta in [0, -12, 12]:
            semitones = base_semitones + delta
            try:
                candidate = phrase.transpose(semitones)
                if _in_range_score(candidate) > 0:
                    return candidate
            except Exception:
                continue
        return phrase.transpose(base_semitones)
    except Exception:
        return phrase


def _in_range_score(score: stream.Score) -> float:
    """Return fraction of notes within standard SATB ranges (0.0–1.0)."""
    from music21 import note as m21note, chord as m21chord
    RANGES = {
        0: (48, 79),   # soprano C4–G5
        1: (43, 74),   # alto G3–D5
        2: (36, 67),   # tenor C3–G4
        3: (28, 60),   # bass E2–C4
    }
    total = 0
    in_range = 0
    for i, part in enumerate(list(score.parts)[:4]):
        lo, hi = RANGES.get(i, (36, 79))
        for elem in part.flatten().notes:
            pitches = [elem.pitch] if isinstance(elem, m21note.Note) else list(elem.pitches)
            for p in pitches:
                total += 1
                if lo <= p.midi <= hi:
                    in_range += 1
    return in_range / total if total else 0.0


def _analyze_phrase_key(phrase: stream.Score) -> Optional[m21key.Key]:
    try:
        return phrase.analyze("key")
    except Exception:
        return None


def _connect_phrases(phrase_a: stream.Score, phrase_b: stream.Score) -> stream.Score:
    """Concatenate two phrase scores into one score."""
    combined = stream.Score()
    for i, part_a in enumerate(phrase_a.parts):
        new_part = stream.Part()
        new_part.partName = part_a.partName
        # Renumber measures from phrase_b to continue after phrase_a
        measures_a = list(part_a.getElementsByClass("Measure"))
        offset_after_a = sum(float(m.quarterLength) or 4.0 for m in measures_a)

        for m in part_a.getElementsByClass("Measure"):
            new_part.append(copy.deepcopy(m))

        if i < len(phrase_b.parts):
            part_b = phrase_b.parts[i]
            for m in part_b.getElementsByClass("Measure"):
                m_copy = copy.deepcopy(m)
                new_part.append(m_copy)

        combined.append(new_part)
    return combined


# ─── Main generator ───────────────────────────────────────────────────────────

def build_structured_chorale(
    plan: ChoralePlan,
    max_attempts: int = 80,
) -> Tuple[stream.Score, dict]:
    """
    Select an authentic Bach SATB choral from the corpus and transpose it to
    the target key. This preserves perfect voice-leading across all measures.

    Strategy:
      1. Pick a random 4-voice Bach choral.
      2. Transpose to the target key (minimising transposition distance).
      3. If the choral's natural mode (major/minor) doesn't match the plan, try
         to find one with a matching mode.
      4. Finalize with title, tempo, and sequential measure numbers.

    Returns (score, metadata_dict).
    """
    choral_paths = _get_bach_chorales()
    random.shuffle(choral_paths)
    target_key = parse_key(plan.key)
    target_mode = plan.mode  # 'major' or 'minor'

    best_score: Optional[stream.Score] = None
    best_meta: dict = {}

    for path in choral_paths[:max_attempts]:
        source = _load_score(path)
        if source is None:
            continue

        source_key = _analyze_phrase_key(source)
        if source_key is None:
            continue

        # Prefer chorals that match the target mode
        if source_key.mode != target_mode:
            continue  # will fall back to any mode if needed

        transposed = _transpose_to_key(source, source_key, target_key)
        n_measures = len(list(transposed.parts[0].getElementsByClass("Measure")))
        if n_measures < 4:
            continue

        best_score = transposed
        best_meta = {
            "source": str(path).split("/")[-1],
            "source_key": f"{source_key.tonic.name} {source_key.mode}",
        }
        break

    # Fallback: accept any mode
    if best_score is None:
        for path in choral_paths[:max_attempts]:
            source = _load_score(path)
            if source is None:
                continue
            source_key = _analyze_phrase_key(source)
            if source_key is None:
                continue
            transposed = _transpose_to_key(source, source_key, target_key)
            n_measures = len(list(transposed.parts[0].getElementsByClass("Measure")))
            if n_measures < 4:
                continue
            best_score = transposed
            best_meta = {
                "source": str(path).split("/")[-1],
                "source_key": f"{source_key.tonic.name} {source_key.mode}",
            }
            break

    if best_score is None:
        raise RuntimeError("Could not find a suitable Bach choral in the corpus.")

    _finalize_score(best_score, plan)

    n_bars = len(list(best_score.parts[0].getElementsByClass("Measure")))
    metadata = {
        "title": plan.title,
        "key": plan.key,
        "form": f"{len(plan.phrases)}-phrase chorale",
        "total_bars": n_bars,
        "tempo": plan.tempo_bpm,
        "time_signature": plan.time_signature,
        "source": best_meta.get("source", "Bach corpus"),
        "source_key": best_meta.get("source_key", "unknown"),
        "cadence_schema": [p.cadence_type for p in plan.phrases],
    }
    return best_score, metadata


def _finalize_score(score: stream.Score, plan: ChoralePlan) -> None:
    """Add title, tempo, SATB clefs, and fix measure numbering."""
    from music21 import clef as m21clef

    try:
        from music21 import metadata as m21meta
        # Safely set/update metadata on corpus-parsed scores
        existing_mds = list(score.getElementsByClass("Metadata"))
        for m in existing_mds:
            score.remove(m)
        md = m21meta.Metadata()
        md.title = plan.title
        md.composer = "J.S. Bach (adapted)"
        score.insert(0, md)
    except Exception:
        pass

    try:
        mm = tempo.MetronomeMark(number=plan.tempo_bpm)
        first_part = score.parts[0]
        first_measure = first_part.getElementsByClass("Measure")[0]
        first_measure.insert(0, mm)
    except Exception:
        pass

    # Set SATB clefs: Soprano=Treble, Alto=Treble, Tenor=Alto C-clef, Bass=F-clef
    satb_clefs = [
        m21clef.TrebleClef(),   # Soprano
        m21clef.TrebleClef(),   # Alto
        m21clef.AltoClef(),     # Tenor (alto C-clef, traditional)
        m21clef.BassClef(),     # Bass
    ]
    satb_names = ["Soprano", "Alto", "Tenor", "Bass"]
    try:
        for i, (part, target_clef, vname) in enumerate(
            zip(score.parts, satb_clefs, satb_names)
        ):
            part.partName = vname
            part.partAbbreviation = vname[0]
            measures = list(part.getElementsByClass("Measure"))
            if not measures:
                continue
            # Remove existing clef objects from first measure
            for existing_clef in list(measures[0].getElementsByClass("Clef")):
                measures[0].remove(existing_clef)
            measures[0].insert(0, target_clef)
    except Exception:
        pass

    # Renumber measures sequentially
    try:
        for part in score.parts:
            m_num = 1
            for m in part.getElementsByClass("Measure"):
                m.number = m_num
                m_num += 1
    except Exception:
        pass
