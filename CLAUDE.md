# CLAUDE.md — Photo Rater AI

## Project Overview
Photo Rater AI is a local-first, privacy-focused web application that objectively evaluates, ranks, and curates photos using multimodal vision models via **Ollama**. It acts as a brutally honest, cold photographic judge, scoring images across real-world visual appeal, facial clarity, lighting quality, and composition.

---

## Technical Stack
- **Backend Framework**: Python 3.10+, FastAPI, Uvicorn
- **AI/Vision Engine**: Ollama (`ollama` Python client, supports `gemma4:latest`, `gemma3`, `llama3.2-vision`, `llava`)
- **Database**: SQLite (`photo_rater.db`) via `sqlite3`
- **Data Validation & Schemas**: Pydantic v2
- **Image Processing**: Pillow (`PIL`)
- **Frontend**: HTML5, Vanilla JavaScript (ES Modules), Vanilla CSS (Glassmorphism design system)

---

## Development & Operational Commands

### Environment Setup
```powershell
# Create virtual environment using uv or venv
uv venv .venv

# Activate environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### Running the Web Server
```powershell
# Run the application server directly
python main.py

# Optional: Run with hot-reloading for development
python main.py --reload
```
App will be accessible at: `http://127.0.0.1:8000`

### Prerequisites (Ollama Service)
```powershell
# Ensure Ollama is running locally
ollama serve

# Pull vision model
ollama pull gemma4:latest
```

### Running Tests & Verification
```powershell
# Run main unit test suite
.\.venv\Scripts\python.exe test_refactoring.py

# Run end-to-end setup & inference verification
.\.venv\Scripts\python.exe test_setup.py
```

---

## Codebase Architecture & Key Files

```
photo_rater/
├── config.py             # System prompt, scoring rubrics, POST_READY_THRESHOLD (7.5), GENERATION_TEMPERATURE (0.0), GENERATE_TIMEOUT_SECONDS (300)
├── database.py           # SQLite persistence layer (photo_rater.db) for storing ratings & evaluation metadata
├── evaluator.py          # OllamaEvaluator wrapper, JSON extractor/parser, score clamping & fallback logic
├── main.py               # FastAPI REST endpoints & static file hosting
├── models.py             # Pydantic data schemas (PhotoEvaluationResult, TechnicalBreakdown, etc.)
├── utils.py              # Directory scanning, image downscaling, base64 encoding, and CSV export
├── test_refactoring.py   # Unit test suite covering score clamping, prompt rules, and DB persistence
├── test_setup.py         # Integration test & sample image generator
└── static/               # Single Page Application (SPA) frontend
    ├── index.html        # HTML5 layout
    ├── css/styles.css    # Modern glassmorphism dark mode design system
    └── js/
        ├── app.js        # Main UI state machine & API client
        └── components.js # Vanilla JS UI renderer components (leaderboard, cards, score badges)
```

---

## Core System Prompt & Evaluation Rules

1. **Scoring Scale (0.0 to 10.0)**:
   - `overall_rating`: Real-world impression (7.5+ is rare & earned; 5.5–7.4 is forgettable snapshot).
   - Subscores: `facial_clarity_score`, `attractiveness_score`, `lighting_quality_score`, `composition_score`.
2. **`is_post_ready` Criterion**:
   - `overall_rating >= 7.5` AND `facial_clarity_score >= 7.5` AND no individual subscore below `5.5`.
   - `POST_READY_THRESHOLD = 7.5` in `config.py` is interpolated directly into `SYSTEM_PROMPT`.
3. **Target Person Priority**:
   - Target cue matching ALWAYS takes precedence over visual prominence. Prominence is only used as a tiebreaker when no cue is provided.
   - If target person cue is given but missing from frame: `contains_target_person: false`, all scores `0.0`, explain mismatch in `unbiased_summary`.
4. **Deterministic Generation**:
   - `GENERATION_TEMPERATURE` is set to `0.0` for reproducible, schema-adherent inference.
5. **Zero Flaws Guidance**:
   - If a photo has no notable technical flaws, `key_technical_flaws` returns an empty array `[]` rather than inventing nitpicks.

---

## Code Style & Conventions

- **Python**: PEP 8 style, clear type hinting (`typing`), Pydantic models for data boundaries, `logging` module for structured logs.
- **Error Handling**: Graceful error wrappers (`_error_result`) so failures in individual image processing don't crash batch jobs.
- **Frontend**: Vanilla JS (no heavy frameworks like React/Vue unless requested), CSS variables for design tokens (`--bg-primary`, `--glass-bg`, `--accent-color`), high-contrast modern glassmorphic aesthetics.
- **Imports**: Clean sectioning (stdlib -> 3rd party -> local modules).
