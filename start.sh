#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "🎼  Bach Chorale Harmonizer"
echo "──────────────────────────────"

# ── Check / install dependencies ──────────────────────────────────────────────
if ! python3 -c "import fastapi, music21, httpx, numpy, pypdf" 2>/dev/null; then
  echo "⚙  Installing dependencies…"
  pip3 install -q -r requirements.txt
fi

# ── Copy corpus documents ──────────────────────────────────────────────────────
PDF="Concepts of Bach's Composition Style.pdf"
if [ -f "$PDF" ] && [ ! -f "corpus/Concepts_of_Bach_Composition_Style.pdf" ]; then
  cp "$PDF" "corpus/Concepts_of_Bach_Composition_Style.pdf"
  echo "📄  Copied PDF to corpus/"
fi
if [ -f "RULES.txt" ] && [ ! -f "corpus/RULES.txt" ]; then
  cp "RULES.txt" "corpus/RULES.txt"
  echo "📄  Copied RULES.txt to corpus/"
fi

# ── Launch backend ─────────────────────────────────────────────────────────────
echo "🚀  Starting on http://127.0.0.1:8010"
echo ""
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8010 --reload
