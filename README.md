# Bach Chorale Harmonizer: Text-to-SATB

Generate four-voice Bach chorales from arbitrary text input using LLMs + symbolic music theory.

**Status:** ✅ Ready for publication · Final draft submitted to TISMIR 2026

---

## Features

🎼 **Text-driven** — Convert any verse, poem, or prayer into a complete SATB chorale  
🎵 **Multiple formats** — Export as MusicXML, ABC, or MIDI  
🎹 **Web UI** — Intuitive interface with score playback + musicological commentary  
📖 **RAG-enhanced** — Responses grounded in Bach style guides and music theory  
✨ **Deterministic** — Same text always produces the same catalog number (BWV AI-XXXXXX)

---

## Quick Start

### Prerequisites
- Python 3.11+
- Ollama with llama3.1:8b

### Installation
```bash
git clone https://github.com/captaldebuch/Text-to-SATB
cd Text-to-SATB
ollama pull llama3.1:8b
./start.sh
# Open http://127.0.0.1:8010
```

---

## What's Inside

- **backend/** — FastAPI server + music generation pipeline
- **frontend/** — Web UI with score rendering + MIDI playback  
- **corpus/** — RAG knowledge base for commentary
- **evaluation/** — Metrics comparing authentic Bach vs. AI-generated
- **output/** — 34 example chorales in MusicXML/ABC/MIDI

## Evaluation: The Bach Paradox

Authentic Bach chorale harmonies frequently violate textbook rules—for rhetorical effect. Our system, adhering strictly to rules, scores higher on formal metrics but reveals that style is found in expressive *deviation* from rules, not adherence.

See **scientific_article.md** for the full research paper.

## Citation

```bibtex
@article{fresquet2026texttosatb,
  title={Text-to-SATB: A Hybrid LLM-Symbolic Approach to Bach Chorale Generation},
  author={Fresquet, Xavier},
  journal={Transactions of the International Society for Music Information Retrieval},
  year={2026}
}
```

## License

MIT (code) + CC-BY-4.0 (generated scores). See LICENSE file.

---

Author: Xavier Fresquet | Sorbonne Université / SCAI
