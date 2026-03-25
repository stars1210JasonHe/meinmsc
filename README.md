# MeinMSC

A browser-based classical music visualizer and discovery platform. Search, play, and visualize MIDI files with real-time piano roll, keyboard animation, sheet music notation, AI-powered recommendations, and an interactive composer world map.

![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)
![Python](https://img.shields.io/badge/python-3.11+-blue?style=flat-square)
![Vue](https://img.shields.io/badge/vue-3-green?style=flat-square)

[中文文档](README_CN.md)

## Demo

[![Watch the demo](https://img.youtube.com/vi/6QluZHnh2wM/maxresdefault.jpg)](https://youtu.be/6QluZHnh2wM)

## Features

**Playback & Visualization**
- Real-time piano roll waterfall with per-track coloring and particle effects
- Animated keyboard with note highlighting
- Multi-color waveform display
- Sheet music notation view (synchronized to playback)
- AI-generated cover art (Oil Painting, Watercolor, Cyberpunk, and more)
- HQ Mode — server-side SoundFont rendering for studio-quality audio

**Search & Discovery**
- Smart search with FTS5 + LLM extraction (supports any language)
- Ask Mode — describe a mood, get AI-curated recommendations
- Find Similar — 768D audio embedding cosine similarity search
- Music Map Explorer — 450+ composers plotted by birthplace with timeline animation

**Library Management**
- Browse by composer, era, instrument, or collection
- Playlists, favorites, play history
- Upload your own MIDI files
- Import from local directories

## Quick Start

### Prerequisites

- [Python 3.11+](https://www.python.org/)
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- [Node.js 18+](https://nodejs.org/)
- [FluidSynth](https://www.fluidsynth.org/) (optional — for HQ mode)

### Installation

```bash
# Clone
git clone https://github.com/stars1210JasonHe/meinmsc.git
cd meinmsc

# Install Python dependencies
uv sync

# Install frontend dependencies
cd frontend && npm install && cd ..

# Configure
cp .env.example .env
# Edit .env with your API keys (all optional)

# Initialize database
uv run python scripts/init_db.py

# Download demo MIDI files (~30 public domain classics)
uv run python scripts/download_demo_midi.py

# Build frontend
cd frontend && npm run build && cd ..

# Start
uv run uvicorn api.main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000

### Upload Your Own MIDI

Click **Upload** in the top bar, or place `.mid` files in `data/output_midi/` and run:

```bash
uv run python scripts/import_library.py data/output_midi/
```

## API Keys (All Optional)

MeinMSC works without any API keys — you can search, play, and visualize MIDI files. API keys unlock additional features:

| Key | Feature | Get it at |
|-----|---------|-----------|
| `OPENAI_API_KEY` | Ask Mode (AI recommendations), background info | [platform.openai.com](https://platform.openai.com/api-keys) |
| `GOOGLE_API_KEY` | AI cover art generation | [aistudio.google.com](https://aistudio.google.com/apikey) |
| `GOOGLE_MAPS_API_KEY` | Music Map Explorer | [console.cloud.google.com](https://console.cloud.google.com/apis/credentials) |

## HQ Mode Setup

HQ Mode renders MIDI through FluidSynth with a SoundFont for dramatically better audio quality.

1. Install FluidSynth:
   - **Windows:** Download from [github.com/FluidSynth/fluidsynth/releases](https://github.com/FluidSynth/fluidsynth/releases), add `bin/` to PATH
   - **macOS:** `brew install fluidsynth`
   - **Linux:** `sudo apt install fluidsynth`

2. Download a SoundFont (`.sf2` file) and place it in `soundfonts/default.sf2`:
   - [FluidR3_GM](https://github.com/urish/cinto/blob/master/FluidR3_GM.sf2) (~140MB, recommended)
   - [MuseScore_General](https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf2) (~200MB, good quality)

## Tech Stack

- **Backend:** Python, FastAPI, SQLite, FTS5
- **Frontend:** Vue 3, Vite, Pinia
- **Audio:** Tone.js (browser), FluidSynth (HQ)
- **AI:** OpenAI GPT-4.1 (recommendations), Google Gemini (cover art)
- **Embeddings:** CLaMP3 768D MIDI embeddings
- **Maps:** Google Maps JavaScript API

## Project Structure

```
meinmsc/
├── api/                    # FastAPI backend
│   ├── routes/             # API endpoints
│   ├── services/           # Business logic
│   └── workers/            # Background tasks
├── frontend/               # Vue 3 frontend
│   └── src/
│       ├── components/     # Vue components
│       ├── lib/            # Canvas renderers (piano-roll, keyboard, waveform)
│       └── stores/         # Pinia state
├── scripts/                # Utility scripts
├── data/                   # Database + MIDI files
└── soundfonts/             # SoundFont files for HQ mode
```

## License

MIT — see [LICENSE](LICENSE)

## Author

**Yeqiu He** — Independent Developer

- GitHub: [stars1210JasonHe](https://github.com/stars1210JasonHe)
- Email: heyeqiu1210@gmail.com
- LinkedIn: [yeqiu-he](https://www.linkedin.com/in/yeqiu-he-8b8171246/)
