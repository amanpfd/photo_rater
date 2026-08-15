# 📸 Photo Rater AI — Objective & Unbiased Photo Quality Curation Engine

A privacy-first, local-only web application that objectively evaluates, ranks, and curates photos using multimodal vision LLMs via **Ollama**.

Designed like a cold, unfiltered photographic critic — giving brutally honest feedback, real-world attractiveness/appeal ratings, eye clarity scores, lighting analysis, and composition evaluations without LLM sugarcoating.

---

## ✨ Features

- **🔒 Local-First & Privacy-Focused**: Direct disk folder access — no uploading photos to third-party cloud servers.
- **🎯 Real-World Unbiased Calibration**: Stricter scoring rubric (0.0 to 10.0 scale) calibrated like a social media algorithm or fashion critic.
- **👤 Attractiveness & Main Subject Isolation**: Automatic main subject identification in multi-person shots with specific target person visual cues.
- **💾 SQLite Database Persistence**: Ratings, sub-scores, flaw breakdowns, and edit recommendations persist automatically in a local `photo_rater.db` database.
- **📊 Ranked Leaderboard & CSV Export**: Instant sorting by score, attractiveness, facial clarity, lighting, or composition, with one-click CSV export.
- **⚡ Single & Batch Inference Modes**: Analyze photos one-by-one or queue full local directories with real-time progress bars and pause/resume controls.
- **🎨 Glassmorphic UI**: High-contrast dark theme UI built with Vanilla JavaScript and CSS.

---

## 🛠️ Technology Stack

- **Backend**: FastAPI, Uvicorn, Python 3.10+
- **Inference Engine**: Ollama (Multimodal Vision Models: `gemma4:latest`, `gemma3`, `llama3.2-vision`)
- **Database**: SQLite3 (`photo_rater.db`)
- **Frontend**: HTML5, Vanilla JavaScript (ES6 Modules/Classes), Vanilla CSS (Glassmorphism design tokens)

---

## 🚀 Quick Start

### 1. Prerequisites

Make sure [Ollama](https://ollama.com/) is installed and running locally:

```bash
ollama serve
```

Pull your preferred vision model (recommended: `gemma4`):

```bash
ollama pull gemma4:latest
```

### 2. Environment Setup

Using `uv` (recommended) or standard `venv`:

```bash
# Create virtual environment
uv venv .venv

# Activate environment (Windows PowerShell)
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### 3. Run the Application

Start the web application server:

```bash
python main.py
```

Or run with development auto-reload enabled:

```bash
python main.py --reload
```

Open your browser and navigate to:
👉 **[http://127.0.0.1:8000](http://127.0.0.1:8000)**

---

## 📁 Folder Structure

```
photo_rater/
├── config.py             # System prompts, scoring rubrics, and model configs
├── database.py           # SQLite database persistence manager
├── evaluator.py          # Ollama vision model API wrapper & JSON schema parser
├── main.py               # FastAPI web server and REST API endpoints
├── models.py             # Pydantic data schemas
├── utils.py              # Directory scanning & CSV export utilities
├── photo_rater.db        # Local SQLite database (git-ignored)
├── requirements.txt      # Python dependencies
├── .env.example          # Sample environment configuration
├── .gitignore            # Git exclusion rules
└── static/               # Web application UI assets
    ├── index.html        # Main SPA UI structure
    ├── css/
    │   └── styles.css    # Design tokens & glassmorphism layout
    └── js/
        ├── app.js        # Main UI state controller & API integration
        └── components.js # Reusable component renderers (cards, tables, badges)
```

---

## 📝 License

MIT License. Designed for objective, private, local photo curation.
