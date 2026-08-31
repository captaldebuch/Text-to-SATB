# Bach Chorale Harmonizer — Text to SATB

**Version 2.0 · May 2026**  
Xavier Fresquet · Sorbonne Université / SCAI

---

## What it is

A local web application that transforms any text (verse, poem, prayer, prose) into a four-voice Bach-style SATB chorale. The words become the soprano melody lyrics; the system composes the music around them.

**Input:** a text passage  
**Output:** a complete SATB score (MusicXML, ABC, MIDI) with musicological commentary

---

## How to run locally

### Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| Python | 3.11+ | `python3 --version` |
| [Ollama](https://ollama.ai) | latest | must be running as a background service |
| llama3.1:8b | — | `ollama pull llama3.1:8b` |
| nomic-embed-text | — | `ollama pull nomic-embed-text` |

### First launch

```bash
# 1 — clone / navigate to the project folder
cd bach-choral-notagen

# 2 — (optional) create a virtual environment
python3 -m venv .venv && source .venv/bin/activate

# 3 — start the app  (installs Python deps automatically on first run)
./start.sh
```

The script installs all Python dependencies (`fastapi`, `uvicorn`, `music21`, `httpx`, `pypdf`, `numpy`), copies the corpus documents into `corpus/`, and starts the server with hot-reload.

Open **http://127.0.0.1:8010** in your browser.

### Subsequent launches

```bash
./start.sh          # same command every time
```

### Environment variables (optional)

```bash
OLLAMA_URL=http://localhost:11434   # default — change if Ollama runs on another host
BACH_LLM=llama3.1:8b               # swap for any Ollama-compatible model
```

### Rebuilding the RAG index

The RAG index (`corpus/index.json`) is built automatically on first startup. If you add documents to `corpus/`, force a rebuild via:

```bash
curl -s -X POST http://127.0.0.1:8010/index
```

---

## Architecture

```
User text
    │
    ▼
[1] LLM prompt analysis          (Ollama · llama3.1:8b)
    → key, tempo, title, subtitle, mood
    │
    ▼
[2] Soprano melody generation    (backend/src/melody.py)
    → LLM syllabifies text, assigns pitches + durations
    → fallback: rule-based arch melody if LLM fails
    → music21 Part with lyrics attached note-by-note
    │
    ▼
[3] SATB harmonization           (backend/src/harmonize.py)
    → scale-degree chord selection per soprano note
    → greedy voice-leading: bass → tenor → alto
    → phrase ends: root-position chord, V cadences
    → copyright / composer metadata injected
    │
    ▼
[4] Voice-leading analysis       (backend/src/analyze.py)
    → parallel 5ths/8ths, voice crossing, spacing
    → leading-tone resolution, augmented intervals
    → cadence detection (PAC / HC / IAC / DC)
    → quality score 0–100
    │
    ▼
[5] Symbolic repair              (backend/src/repair.py)
    → octave-shift fixes for range violations
    → spacing corrections
    │
    ▼
[6] Export                       (FastAPI · music21)
    → MusicXML · ABC · MIDI (base64)
    → metadata: title, BWV AI-XXXXXX subtitle,
      "J.S. Bach × {model}" composer,
      "© Xavier Fresquet, Sorbonne Université"
    │
    ▼
[7] RAG commentary               (backend/src/rag.py)
    → corpus: "Concepts of Bach's Composition Style" PDF + RULES.txt
    → nomic-embed-text embeddings, cosine similarity retrieval
    → llama3.1:8b generates 300–500 word musicological commentary
    → references the source text + harmonic analysis
```

**Stack:** FastAPI · music21 9.1 · Ollama · httpx · numpy · pypdf  
**Frontend:** vanilla JS · OpenSheetMusicDisplay · html-midi-player · SSE stream

---

## Score metadata

Every generated score carries:

| Field       | Value                                       |
|-------------|---------------------------------------------|
| Title       | LLM-extracted title from the text (3–6 words) |
| Subtitle    | `BWV AI-XXXXXXX · musical description`      |
| Composer    | `J.S. Bach × llama3.1:8b` (model-dependent) |
| Copyright   | `© Xavier Fresquet, Sorbonne Université`   |

The BWV-AI number is deterministic: SHA-256 hash of the input text, mapped to a 7-digit integer. The same verse always produces the same catalog number.

---

## Key files

```
bach-choral-notagen/
├── start.sh                    launch script
├── requirements.txt
├── corpus/                     RAG knowledge base
│   ├── Concepts_of_Bach_Composition_Style.pdf
│   ├── RULES.txt
│   └── index.json              pre-built embedding index
├── frontend/
│   └── index.html              single-page app (OSMD + MIDI player)
└── backend/
    ├── main.py                 FastAPI + SSE pipeline
    └── src/
        ├── melody.py           text → soprano melody (LLM + fallback)
        ├── harmonize.py        soprano → SATB harmonizer
        ├── analyze.py          Bach grammar checker
        ├── repair.py           voice-leading repair engine
        └── rag.py              Ollama RAG commentary generator
```

---

## What was built (changelog)

### v2.0 — Text-driven pipeline (May 2026)
- **melody.py** — LLM syllabifies input text, assigns pitches following Bach arch-phrase conventions; fallback to rule-based scale-walk if LLM fails; continuation logic for short texts (< 10 syllables)
- **harmonize.py** — new SATB harmonizer: scale-degree → Roman numeral chord selection, greedy voice-leading (bass → tenor → alto), phrase-end root-position bass, cadential V chords
- **main.py** — complete pipeline rewrite: text → melody → SATB → analyze → repair → export → commentary (7 SSE steps); fake BWV catalog number from text hash
- **rag.py** — commentary prompt updated to reference source text and syllable count
- **frontend** — verse-input textarea (italic placeholder), example chips with real texts, params banner with subtitle, MIDI player recreated on each result (fixes stale-src bug), score header shows title / subtitle / BWV tag / "J.S. Bach × AI"
- **lyrics** — fixed syllabic attribute logic (begin / middle / end / single) for correct hyphenation rendering in MuseScore/OSMD

### v1.0 — Corpus-based pipeline (May 2026)
- Bach corpus selection (433 chorals from music21), transposition to target key
- 4-voice clef assignment (Treble / Treble / Alto C / Bass F)
- LLM free-text prompt parsing → {key, form, tempo, title, mood}
- Voice-leading analysis: parallel 5ths/8ths, hidden parallels, voice crossing, A-T spacing, augmented intervals, cadences
- Repair engine: octave-shift for range violations
- RAG corpus indexed from PDF + RULES.txt with nomic-embed-text
- MusicXML + ABC + MIDI export + download buttons
- MIDI player (html-midi-player web component)

---

## Roadmap

### Near-term

- [ ] **Bass leap smoothing** — harmonizer currently picks "nearest" chord pitch; large bass octave/7th leaps are the main source of minor violations. Constrain to ≤ P5 motion, falling back to ≤ octave, to produce smoother bass lines
- [ ] **Parallel motion check in harmonizer** — voice-leading rules are checked post-hoc by analyze.py; add pre-emptive parallel-5ths filter during voice selection so violations never occur rather than being corrected after
- [ ] **LLM-guided post-processing** — use llama3.1:8b + analysis report to generate specific correction instructions (e.g. "move tenor in m.12 from B♭3 to G3"), then apply them symbolically via music21; hybrid symbolic + language-model repair loop
- [ ] **Phrase-text alignment** — detect sentence/clause breaks from punctuation (`. , : ; // /`) and force musical phrase cadences at those points rather than just at long notes
- [ ] **Lyric rendering** — verify begin/middle/end/single syllabic marks produce correct hyphenation in OSMD and MuseScore
- [ ] **Multiple harmonization attempts** — generate 3 harmonizations, keep the one with the highest analysis score (mirrors the v1 candidate ranking)

### Medium-term

- [ ] **Figured bass** — optional soprano+bass reduction view (2-voice download)
- [ ] **Key modulation** — allow mid-chorale key changes (relative major/minor, dominant) for extended texts
- [ ] **Time signature variety** — support 3/4 for waltz-like texts; infer from text rhythm
- [ ] **Corpus hybrid mode** — use the text-driven soprano but harmonize with an authentic Bach bass line from the corpus (interpolated to fit the melody)
- [ ] **Score annotation** — overlay Roman numeral analysis directly on the OSMD score using OSMD's cursor API

### Long-term

- [ ] **NotaGen integration** — use NotaGen (port 8001) as an alternative generation backend for the SATB harmonization step
- [ ] **Multiple languages** — extend syllabification to French, German, Latin (important for liturgical texts)
- [ ] **Export to PDF** — integrate LilyPond or MuseScore headless for PDF export
- [ ] **Version history** — save generated chorales per text with a simple local SQLite history

---

## References

- Bach, J.S. *371 vierstimmige Choräle* (Breitkopf & Härtel)
- Aldwell, Schachter & Cadwallader. *Harmony & Voice Leading* (4th ed.)
- Corpus PDF: *Concepts of Bach's Composition Style* (see `corpus/`)
- music21 documentation: https://web.mit.edu/music21/doc/
- OpenSheetMusicDisplay: https://opensheetmusicdisplay.org/

---

*Generated and maintained with Claude Code · Anthropic*
