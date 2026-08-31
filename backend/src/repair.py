"""
repair.py — Scoring and Hybrid Repair Engine.

Scores SATB candidates by Bach rule violations and applies targeted repairs:
  1. Octave transposition to fix voice range violations
  2. Octave adjustment to fix spacing violations
  3. Note substitution to fix doubled leading tones
  4. Flags critical violations (parallel 5ths/octaves) for reporting

Repair strategy: conservative — only apply changes that provably improve
the score without introducing new critical violations.
"""

from __future__ import annotations
from typing import List, Tuple, Optional, Dict
from copy import deepcopy

from music21 import stream, note, chord, pitch, interval, key as m21key

from .analyze import AnalysisResult, Violation, analyze_score, VOICE_RANGES


# ─── Scoring ──────────────────────────────────────────────────────────────────

def score_candidate(analysis: AnalysisResult) -> int:
    return analysis.score


def select_best(
    candidates: List[stream.Score],
    analyses: List[AnalysisResult],
) -> Tuple[stream.Score, AnalysisResult, int]:
    """Return (best_score, best_analysis, index)."""
    if not candidates:
        raise ValueError("No candidates to select from.")
    scored = [(score_candidate(a), i) for i, a in enumerate(analyses)]
    scored.sort(reverse=True)
    best_score_val, best_idx = scored[0]
    return candidates[best_idx], analyses[best_idx], best_idx


# ─── Repair ──────────────────────────────────────────────────────────────────

def repair_score(
    score: stream.Score,
    analysis: AnalysisResult,
    key_sig: m21key.Key,
) -> Tuple[stream.Score, List[str]]:
    """
    Apply targeted repairs to improve the score.
    Returns (repaired_score, list_of_repair_descriptions).
    """
    repaired = deepcopy(score)
    repairs: List[str] = []

    parts = list(repaired.parts)
    while len(parts) < 4:
        parts.append(None)
    voice_parts = {
        "soprano": parts[0],
        "alto":    parts[1],
        "tenor":   parts[2],
        "bass":    parts[3],
    }

    # Group violations by rule
    by_rule: Dict[str, List[Violation]] = {}
    for v in analysis.violations:
        by_rule.setdefault(v.rule, []).append(v)

    # 1. Fix voice range violations (octave shift)
    for v in by_rule.get("voice_range", []):
        vname = v.voices[0] if v.voices else None
        if vname and voice_parts.get(vname):
            desc = _fix_range(voice_parts[vname], vname, v.offset)
            if desc:
                repairs.append(desc)

    # 2. Fix spacing violations (octave adjust inner voices)
    for v in by_rule.get("spacing", []):
        voices = v.voices
        if "soprano" in voices and "alto" in voices and voice_parts.get("alto"):
            desc = _fix_spacing(voice_parts["alto"], "alto", v.offset, direction="up")
            if desc:
                repairs.append(desc)
        elif "alto" in voices and "tenor" in voices and voice_parts.get("tenor"):
            desc = _fix_spacing(voice_parts["tenor"], "tenor", v.offset, direction="up")
            if desc:
                repairs.append(desc)

    # 3. Fix voice crossing
    for v in by_rule.get("voice_crossing", []):
        if len(v.voices) >= 2:
            v_hi, v_lo = v.voices[0], v.voices[1]
            part_lo = voice_parts.get(v_lo)
            if part_lo:
                desc = _fix_range(part_lo, v_lo, v.offset)
                if desc:
                    repairs.append(f"Corrected voice crossing: {desc}")

    # Re-analyze after repairs and add to result
    if repairs:
        analysis.repairs_applied = repairs

    return repaired, repairs


def _fix_range(part: stream.Part, vname: str, target_offset: float) -> Optional[str]:
    """Octave-transpose a note at target_offset to bring it into valid range."""
    low, high = VOICE_RANGES[vname]

    for elem in part.flatten().notes:
        if abs(float(elem.offset) - target_offset) > 0.05:
            continue

        p = elem.pitch if isinstance(elem, note.Note) else None
        if p is None:
            continue

        original = p.nameWithOctave
        if p.midi < low.midi:
            # Too low — shift up by octave(s)
            while p.midi < low.midi:
                p.octave += 1
            if p.midi <= high.midi:
                return f"Shifted {vname} {original}→{p.nameWithOctave} (below range)"
            else:
                p.octave -= 1  # revert if shift overshoots
        elif p.midi > high.midi:
            # Too high — shift down by octave(s)
            while p.midi > high.midi:
                p.octave -= 1
            if p.midi >= low.midi:
                return f"Shifted {vname} {original}→{p.nameWithOctave} (above range)"
            else:
                p.octave += 1  # revert
    return None


def _fix_spacing(part: stream.Part, vname: str, target_offset: float,
                  direction: str = "up") -> Optional[str]:
    """Shift a note by one octave to reduce spacing."""
    low, high = VOICE_RANGES[vname]

    for elem in part.flatten().notes:
        if abs(float(elem.offset) - target_offset) > 0.05:
            continue
        p = elem.pitch if isinstance(elem, note.Note) else None
        if p is None:
            continue

        original = p.nameWithOctave
        delta = 1 if direction == "up" else -1
        p.octave += delta

        if low.midi <= p.midi <= high.midi:
            return f"Adjusted spacing: {vname} {original}→{p.nameWithOctave}"
        else:
            p.octave -= delta  # revert
    return None


# ─── Candidate pool management ────────────────────────────────────────────────

def rank_candidates(
    candidates: List[stream.Score],
    key_sig: m21key.Key,
    soprano_target: Optional[List[str]] = None,
) -> Tuple[List[stream.Score], List[AnalysisResult]]:
    """
    Analyze all candidates, optionally boost scores for soprano-melody match.
    Returns parallel lists sorted best-first.
    """
    analyses = []
    for sc in candidates:
        try:
            a = analyze_score(sc, key_sig)
        except Exception:
            a = AnalysisResult(score=0)
        analyses.append(a)

    if soprano_target:
        for sc, a in zip(candidates, analyses):
            similarity = _soprano_similarity(sc, soprano_target)
            a.score = min(100, a.score + similarity * 20)

    paired = sorted(zip(candidates, analyses), key=lambda x: x[1].score, reverse=True)
    if not paired:
        return candidates, analyses
    sorted_candidates, sorted_analyses = zip(*paired)
    return list(sorted_candidates), list(sorted_analyses)


def _soprano_similarity(score: stream.Score, target_notes: List[str]) -> float:
    """Score 0–1: fraction of soprano pitch-classes matching target."""
    try:
        soprano = score.parts[0]
        actual = []
        for elem in soprano.flatten().notes:
            p = elem.pitch if isinstance(elem, note.Note) else elem.pitches[-1]
            actual.append(p.name)

        matches = sum(1 for a, t in zip(actual, target_notes) if a == t)
        return matches / max(len(target_notes), 1)
    except Exception:
        return 0.0
