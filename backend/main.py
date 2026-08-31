"""
Bach Chorale Notagen — FastAPI Backend (port 8010)

Text-driven pipeline:
  Text → Soprano Melody (LLM) → SATB Harmonization → Analysis → Export

Endpoints:
  POST /harmonize     — SSE stream: text → soprano + SATB → analyze → comment
  GET  /health        — service status
  GET  /output/{name} — serve generated files
  POST /index         — (re)build RAG corpus index
"""

from __future__ import annotations
import asyncio
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import List, Optional

# ── Ensure backend/ is on sys.path so `src` resolves ────────────────────────
_BACKEND_DIR = Path(__file__).parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from music21 import stream, key as m21key
import httpx

from src.form import parse_key
from src.analyze import analyze_score
from src.repair import repair_score
from src import rag as rag_module
from src.melody import text_to_melody, build_soprano_part, fallback_melody
from src.harmonize import harmonize_soprano


# ─── App setup ────────────────────────────────────────────────────────────────

BASE_DIR     = Path(__file__).parent.parent
OUTPUT_DIR   = BASE_DIR / "output"
FRONTEND_DIR = BASE_DIR / "frontend"
OUTPUT_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Bach Chorale Harmonizer", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

_rag_index: Optional[list] = None

OLLAMA_BASE = os.environ.get("OLLAMA_URL", "http://localhost:11434")
LLM_MODEL   = os.environ.get("BACH_LLM", "llama3.1:8b")

_PARSE_SYSTEM = """You are a music theorist specializing in J.S. Bach chorales. A text passage (verse, poem, or prose) will be set as a Bach chorale with soprano melody and SATB harmonization.

Analyze the text's emotional content, imagery, rhythm, and mood to choose appropriate musical parameters.

Respond ONLY with a JSON object — no markdown, no commentary, nothing else:
{
  "key": "<tonic> <major|minor>",
  "tempo": <integer 48–92>,
  "title": "<short evocative title from the text, max 6 words>",
  "subtitle": "<one sentence describing the musical character, e.g. 'A descending chromatic lament in D minor'>",
  "mood": "<2–4 evocative words>"
}

Guidelines:
- key: minor for contemplative / sad / dark / meditative / philosophical; major for joyful / bright / hopeful
  Good minor: D minor (Bach's solemn default), E minor (tender), A minor (intimate)
  Good major: G major (bright), C major (peaceful), D major (triumphant)
- tempo: ♩=52–66 meditative/sad · ♩=72–84 neutral · ♩=88–96 bright/joyful
- title: extract the most evocative phrase from the text (3–6 words max)
- subtitle: musical character description (key, mood, texture — one sentence)
- mood: 2–4 words only"""

_DEFAULTS = {
    "key": "D minor", "tempo": 66,
    "title": "Chorale", "subtitle": "", "mood": "meditative",
}


# ─── Startup ──────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    global _rag_index
    print("[Bach] Starting up…")
    try:
        _rag_index = await rag_module.build_index()
        print(f"[Bach] RAG index ready: {len(_rag_index)} chunks")
    except Exception as e:
        print(f"[Bach] RAG index build failed (non-fatal): {e}")
        _rag_index = []


# ─── Request model ────────────────────────────────────────────────────────────

class HarmonizeRequest(BaseModel):
    prompt: str = "All that we are is the result of what we have thought."


# ─── SSE helper ───────────────────────────────────────────────────────────────

def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


# ─── Prompt parser ────────────────────────────────────────────────────────────

async def parse_prompt(text: str) -> dict:
    """Use Ollama to extract musical parameters from a verse/text prompt."""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                f"{OLLAMA_BASE}/api/chat",
                json={
                    "model": LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": _PARSE_SYSTEM},
                        {"role": "user",   "content": text},
                    ],
                    "stream": False,
                    "options": {"temperature": 0.3, "num_predict": 300},
                },
            )
            r.raise_for_status()
            content = r.json().get("message", {}).get("content", "")
            start = content.find("{")
            end   = content.rfind("}") + 1
            if start >= 0 and end > start:
                parsed = json.loads(content[start:end])
                result = dict(_DEFAULTS)
                result["key"]      = str(parsed.get("key",      _DEFAULTS["key"]))
                result["tempo"]    = int(parsed.get("tempo",    _DEFAULTS["tempo"]))
                result["title"]    = str(parsed.get("title",    _DEFAULTS["title"]))
                result["subtitle"] = str(parsed.get("subtitle", ""))
                result["mood"]     = str(parsed.get("mood",     _DEFAULTS["mood"]))
                return result
    except Exception as e:
        print(f"[Bach] Prompt parse failed: {e}")
    return dict(_DEFAULTS)


# ─── Main harmonize endpoint ──────────────────────────────────────────────────

@app.post("/harmonize")
async def harmonize(req: HarmonizeRequest):
    async def event_stream():
        try:
            # ── Step 1: Interpret the text ─────────────────────────────────────
            yield _sse({"type": "progress", "step": 1, "total": 7,
                        "message": "Interpreting text for key, tempo, mood…"})
            params = await parse_prompt(req.prompt)

            # Generate fake BWV-style catalog number from text hash
            h = int(hashlib.sha256(req.prompt.encode()).hexdigest()[:8], 16)
            bwv_num = h % 9_000_000 + 1_000_000
            params["bwv"] = f"BWV AI-{bwv_num}"

            yield _sse({"type": "params", "params": params,
                        "message": f"→ {params['key']} · ♩={params['tempo']} · {params['mood']}"})

            try:
                key_sig = parse_key(params["key"])
            except Exception:
                key_sig = m21key.Key("D", "minor")

            # ── Step 2: Generate soprano melody from text ──────────────────────
            yield _sse({"type": "progress", "step": 2, "total": 7,
                        "message": "Composing soprano melody from syllables…"})

            melody_data = await text_to_melody(req.prompt, model=LLM_MODEL)
            if not melody_data:
                print("[Bach] LLM melody failed, using rule-based fallback")
                melody_data = fallback_melody(req.prompt, key_sig)

            # ── Step 3: Build soprano Part with lyrics ─────────────────────────
            yield _sse({"type": "progress", "step": 3, "total": 7,
                        "message": "Attaching lyrics to vocal line…"})

            soprano_part = build_soprano_part(melody_data, key_sig)

            # ── Step 4: Harmonize SATB ─────────────────────────────────────────
            yield _sse({"type": "progress", "step": 4, "total": 7,
                        "message": "Harmonizing four voices (SATB)…"})

            bwv_subtitle = params["bwv"]
            if params.get("subtitle"):
                bwv_subtitle += f" · {params['subtitle']}"
            score = harmonize_soprano(
                soprano_part,
                key_sig,
                title=params["title"],
                subtitle=bwv_subtitle,
                tempo_bpm=params["tempo"],
                composer=f"J.S. Bach × {LLM_MODEL}",
                copyright_str=f"© Xavier Fresquet, Sorbonne Université",
            )

            # ── Step 5: Analyse & repair ───────────────────────────────────────
            yield _sse({"type": "progress", "step": 5, "total": 7,
                        "message": "Checking voice-leading and applying corrections…"})

            analysis = analyze_score(score, key_sig)
            repaired_score, repairs = repair_score(score, analysis, key_sig)
            try:
                final_analysis = analyze_score(repaired_score, key_sig)
                final_analysis.repairs_applied = repairs
            except Exception:
                final_analysis = analysis
                final_analysis.repairs_applied = repairs

            # ── Step 6: Export ─────────────────────────────────────────────────
            yield _sse({"type": "progress", "step": 6, "total": 7,
                        "message": "Exporting MusicXML, ABC and MIDI…"})

            musicxml_str = _export_musicxml(repaired_score)
            abc_str      = _export_abc(repaired_score)
            midi_b64     = _export_midi_b64(repaired_score)

            timestamp = int(time.time())
            slug = params["title"].replace(" ", "_").replace("/", "-")[:30]
            xml_path = OUTPUT_DIR / f"{slug}_{timestamp}.musicxml"
            abc_path = OUTPUT_DIR / f"{slug}_{timestamp}.abc"
            mid_path = OUTPUT_DIR / f"{slug}_{timestamp}.mid"
            xml_path.write_text(musicxml_str, encoding="utf-8")
            if abc_str:
                abc_path.write_text(abc_str, encoding="utf-8")
            if midi_b64:
                import base64
                mid_path.write_bytes(base64.b64decode(midi_b64))

            # ── Step 7: Commentary ─────────────────────────────────────────────
            yield _sse({"type": "progress", "step": 7, "total": 7,
                        "message": "Generating musicological commentary…"})

            n_measures = 0
            if repaired_score.parts:
                n_measures = len(list(repaired_score.parts[0].getElementsByClass(stream.Measure)))
            cadence_types = [c.get("type", "?") for c in final_analysis.to_dict().get("cadences", [])]

            form_meta = {
                "form": "text-driven chorale",
                "total_bars": n_measures,
                "cadence_schema": cadence_types,
                "source_text": req.prompt[:300],
                "syllable_count": len(melody_data.get("syllables", [])),
            }

            commentary = await rag_module.generate_commentary(
                analysis_dict=final_analysis.to_dict(),
                key_str=params["key"],
                form_metadata=form_meta,
                index=_rag_index or [],
            )

            # ── Final result ───────────────────────────────────────────────────
            yield _sse({
                "type": "result",
                "musicxml":  musicxml_str,
                "abc":       abc_str or "",
                "midi_b64":  midi_b64 or "",
                "analysis":  final_analysis.to_dict(),
                "form":      form_meta,
                "params":    params,
                "commentary": commentary,
                "files": {
                    "musicxml": f"/output/{xml_path.name}",
                    "abc":  f"/output/{abc_path.name}" if abc_str else None,
                    "midi": f"/output/{mid_path.name}" if midi_b64 else None,
                },
            })

        except Exception as e:
            import traceback
            traceback.print_exc()
            yield _sse({"type": "error", "message": str(e)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ─── Export helpers ───────────────────────────────────────────────────────────

def _export_musicxml(score: stream.Score) -> str:
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            fp = Path(tmpdir) / "score.musicxml"
            result_path = score.write("musicxml", fp=str(fp))
            actual = Path(result_path) if result_path else fp
            if actual.exists():
                content = actual.read_text(encoding="utf-8")
                if content.strip().startswith("<"):
                    return content
            for f in Path(tmpdir).iterdir():
                if f.suffix in (".xml", ".musicxml"):
                    return f.read_text(encoding="utf-8")
    except Exception as e:
        print(f"[Bach] MusicXML export failed: {e}")
    return ""


def _export_midi_b64(score: stream.Score) -> Optional[str]:
    import base64
    try:
        with tempfile.NamedTemporaryFile(suffix=".mid", delete=False) as f:
            fname = f.name
        score.write("midi", fp=fname)
        data = Path(fname).read_bytes()
        os.unlink(fname)
        return base64.b64encode(data).decode("ascii")
    except Exception as e:
        print(f"[Bach] MIDI export failed: {e}")
        return None


def _export_abc(score: stream.Score) -> Optional[str]:
    try:
        with tempfile.NamedTemporaryFile(suffix=".abc", delete=False) as f:
            fname = f.name
        score.write("abc", fp=fname)
        content = Path(fname).read_text(encoding="utf-8")
        os.unlink(fname)
        return content
    except Exception as e:
        print(f"[Bach] ABC export failed (non-fatal): {e}")
        return None


# ─── Supporting endpoints ─────────────────────────────────────────────────────

@app.get("/health")
async def health():
    ollama_ok = await rag_module.check_ollama()
    return {
        "status": "ok",
        "rag_chunks": len(_rag_index or []),
        "ollama": ollama_ok,
    }


@app.post("/index")
async def rebuild_index():
    global _rag_index
    _rag_index = await rag_module.build_index(force=True)
    return {"chunks": len(_rag_index)}


@app.get("/output/{filename}")
async def serve_output(filename: str):
    fpath = OUTPUT_DIR / filename
    if not fpath.exists():
        raise HTTPException(404, "File not found")
    media_type = "application/xml" if filename.endswith(".musicxml") else "text/plain"
    return FileResponse(str(fpath), media_type=media_type, filename=filename)


# Serve frontend
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8010, log_level="info")
