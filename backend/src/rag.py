"""
rag.py — Ollama-powered RAG Commentary Generator.

Pipeline:
1. Load and chunk the local musicology corpus (PDF + TXT)
2. Embed chunks with nomic-embed-text via Ollama
3. On query: embed the question, find top-k chunks by cosine similarity
4. Pass chunks + analysis context to a local LLM for commentary

Commentary prompt describes:
- The harmonic structure and cadence schema
- Violations found and repairs applied
- Why each correction reflects Bach's style (grounded in corpus)
"""

from __future__ import annotations
import json
import hashlib
import re
import os
import asyncio
from pathlib import Path
from typing import List, Dict, Optional

import httpx
import numpy as np

OLLAMA_BASE = os.environ.get("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = "nomic-embed-text"
CHAT_MODEL  = os.environ.get("BACH_LLM", "llama3.1:8b")

CHUNK_SIZE    = 400   # words per chunk
CHUNK_OVERLAP = 60
MIN_RELEVANCE = 0.45

INDEX_PATH = Path(__file__).parent.parent.parent / "corpus" / "index.json"
CORPUS_DIR = Path(__file__).parent.parent.parent / "corpus"


# ─── Corpus indexing ──────────────────────────────────────────────────────────

def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return "\n\n".join(p.extract_text() or "" for p in reader.pages)
    except Exception as e:
        return f"[PDF read error: {e}]"


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:
        return f"[Text read error: {e}]"


def _chunk_text(text: str, source: str) -> List[Dict]:
    text = re.sub(r"\s+", " ", text).strip()
    words = text.split()
    if not words:
        return []
    step = CHUNK_SIZE - CHUNK_OVERLAP
    chunks = []
    for i in range(0, len(words), step):
        w = words[i: i + CHUNK_SIZE]
        if len(w) < 20:
            continue
        body = " ".join(w)
        cid = hashlib.md5(f"{source}:{i}:{body[:80]}".encode()).hexdigest()[:12]
        chunks.append({"id": cid, "source": source, "text": body, "vector": None})
    return chunks


async def _embed_text(text: str) -> Optional[List[float]]:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                f"{OLLAMA_BASE}/api/embeddings",
                json={"model": EMBED_MODEL, "prompt": text},
            )
            r.raise_for_status()
            return r.json().get("embedding")
    except Exception:
        return None


async def build_index(force: bool = False) -> List[Dict]:
    """Scan corpus/, embed all documents, save to index.json."""
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)

    # Also include the PDF from project root
    project_pdf = Path(__file__).parent.parent.parent / "Concepts of Bach's Composition Style.pdf"
    if project_pdf.exists():
        target = CORPUS_DIR / "Concepts_of_Bach_Composition_Style.pdf"
        if not target.exists():
            import shutil
            shutil.copy2(str(project_pdf), str(target))

    if INDEX_PATH.exists() and not force:
        try:
            data = json.loads(INDEX_PATH.read_text())
            if data:
                return data
        except Exception:
            pass

    docs = []
    for f in CORPUS_DIR.iterdir():
        if f.suffix.lower() == ".pdf":
            docs.append(("pdf", f))
        elif f.suffix.lower() in (".txt", ".md"):
            docs.append(("text", f))

    all_chunks: List[Dict] = []
    for dtype, fpath in docs:
        raw = _read_pdf(fpath) if dtype == "pdf" else _read_text(fpath)
        chunks = _chunk_text(raw, fpath.name)
        for chunk in chunks:
            vec = await _embed_text(chunk["text"])
            chunk["vector"] = vec
        all_chunks.extend([c for c in chunks if c["vector"] is not None])

    if all_chunks:
        INDEX_PATH.write_text(json.dumps(all_chunks, ensure_ascii=False))

    return all_chunks


def _cosine(a: List[float], b: List[float]) -> float:
    va, vb = np.array(a, dtype=float), np.array(b, dtype=float)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    return float(np.dot(va, vb) / denom) if denom > 0 else 0.0


async def retrieve(query: str, index: List[Dict], top_k: int = 4) -> List[str]:
    """Embed query and return top-k relevant text chunks."""
    q_vec = await _embed_text(query)
    if q_vec is None:
        return []
    scored = []
    for chunk in index:
        if chunk.get("vector"):
            sim = _cosine(q_vec, chunk["vector"])
            if sim >= MIN_RELEVANCE:
                scored.append((sim, chunk["text"]))
    scored.sort(reverse=True)
    return [text for _, text in scored[:top_k]]


# ─── Commentary generation ────────────────────────────────────────────────────

async def generate_commentary(
    analysis_dict: dict,
    key_str: str,
    form_metadata: dict,
    index: Optional[List[Dict]] = None,
) -> str:
    """Generate a human-readable musicological commentary via Ollama."""
    violations = analysis_dict.get("violations", [])
    cadences   = analysis_dict.get("cadences", [])
    rns        = analysis_dict.get("roman_numerals", [])
    repairs    = analysis_dict.get("repairs_applied", [])
    phrase_structure = analysis_dict.get("phrase_structure", [])
    score_val  = analysis_dict.get("score", 0)

    # Build context from RAG if index is available
    rag_context = ""
    if index:
        query = (
            f"Bach chorale style rules, {key_str}, "
            + ", ".join(v["rule"] for v in violations[:3])
        )
        chunks = await retrieve(query, index)
        if chunks:
            rag_context = "\n\n---\nReference passages from musicology corpus:\n"
            rag_context += "\n\n".join(f"[Source] {c[:600]}" for c in chunks)

    # Format analysis summary
    viol_summary = "\n".join(
        f"  - [{v['severity'].upper()}] m.{v['measure']}: {v['description']}"
        for v in violations[:8]
    ) or "  None found."

    cadence_summary = "\n".join(
        f"  - {c['description']}" for c in cadences
    ) or "  No cadences detected."

    repair_summary = "\n".join(f"  - {r}" for r in repairs) or "  None applied."

    phrase_summary = "\n".join(
        f"  - Phrase {p['phrase']} (mm. {p['measures']}): {p['cadence']} — {p['description']}"
        for p in phrase_structure
    ) or "  Phrase structure not detected."

    rn_str = " | ".join(rns[:16]) if rns else "Not analyzed"

    source_text = form_metadata.get("source_text", "")
    syllable_count = form_metadata.get("syllable_count", "")

    prompt = f"""You are a musicology professor specializing in J.S. Bach's choral style.

A text passage has been set as a Bach-style SATB chorale using AI. Provide a concise but insightful commentary (300–500 words) covering:
1. How the text's meaning and emotion are reflected in the musical choices (key, tempo, phrase structure)
2. The harmonic language (Roman numerals, functional progressions)
3. The voice-leading quality (violations found, corrections made)
4. What makes this chorale Bachian or where it deviates from Bach's style

CHORALE ANALYSIS REPORT:
Source text: {source_text or 'N/A'}
Key: {key_str}
Form: {form_metadata.get('form', 'N/A')}
Total bars: {form_metadata.get('total_bars', 'N/A')}
Syllables set: {syllable_count or 'N/A'}
Cadence schema: {' | '.join(form_metadata.get('cadence_schema', []))}
Quality score: {score_val}/100

Phrase structure:
{phrase_summary}

Harmonic progression (first 16 chords):
{rn_str}

Cadences:
{cadence_summary}

Voice-leading violations:
{viol_summary}

Corrections applied:
{repair_summary}
{rag_context}

Write your commentary in English. Be specific about measure numbers when relevant.
Focus on pedagogical insight — what would Bach do differently?"""

    try:
        async with httpx.AsyncClient(timeout=120) as client:
            r = await client.post(
                f"{OLLAMA_BASE}/api/chat",
                json={
                    "model": CHAT_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                    "options": {"temperature": 0.7, "num_predict": 600},
                },
            )
            r.raise_for_status()
            data = r.json()
            return data.get("message", {}).get("content", "Commentary unavailable.")
    except Exception as e:
        return f"[Commentary generation failed: {e}]"


async def check_ollama() -> bool:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{OLLAMA_BASE}/api/tags")
            return r.status_code == 200
    except Exception:
        return False
