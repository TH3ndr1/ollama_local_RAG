# Institute RAG (LlamaIndex + Ollama)

Local RAG pipeline over your Institute repository using LlamaIndex and Ollama.

## Prerequisites

- Python 3.10+
- macOS (tested on Apple Silicon)
- Ollama installed and running
  - Install (macOS): `brew install --cask ollama`
  - Start server: `ollama serve`
  - Pull models (first run will auto‑pull if missing):
    - `ollama pull llama3`
    - `ollama pull nomic-embed-text`
- Optional (better PPT/PPTX coverage with WMF images): LibreOffice
  - macOS: `brew install --cask libreoffice`

## Install (chronological, step-by-step)

1) System prerequisites (macOS)

```bash
# Install Ollama (required)
brew install --cask ollama

# Optional: LibreOffice for PPT/PPTX→PDF fallback (improves WMF-heavy decks)
brew install --cask libreoffice
```

2) Clone and enter the project

```bash
git clone <your-github-url> institute_rag
cd institute_rag
```

3) Create a virtual environment and install Python dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

4) Start Ollama and pull models (in a second terminal)

```bash
ollama serve
# in another terminal (or after serve is running):
ollama pull llama3
ollama pull nomic-embed-text
```

5) Verify the CLI is available

```bash
institute-rag --help
```

If you’ve completed steps 1–5, you’re done with setup. Continue below to “Index your documents” and “Ask questions/Chat”. You do not need the Makefile.

### Alternative: Makefile (optional)

Instead of steps 3–5 above, you can use the Makefile shortcuts:

```bash
# 1) Create venv and install deps (replaces step 3)
make setup

# 2) Pull Ollama models (replaces part of step 4)
make models

# 3) Start Ollama server (foreground) (replaces part of step 4)
make serve-ollama

# 4) Build index (override SOURCE/STORE as needed)
make index SOURCE="/path/to/data" STORE="/path/to/storage"

# 5) Ask a question
make query QUESTION="Vat dit document samen" STORE="/path/to/storage"

# Chat interactively
make chat STORE="/path/to/storage"
```

Fresh machine notes:

- All Python runtime dependencies are pinned in `pyproject.toml` under `[project.dependencies]`.
- Running `pip install -e .` in a fresh virtualenv installs everything reproducibly.
- Ollama is not a Python dependency; install via Homebrew.
- LibreOffice (for PPTX→PDF fallback) is not a Python dependency; install via Homebrew.

## Index your documents

```bash
institute-rag index \
  --source "/Users/tom/Provivo/SynologyDrive/Innocom/Institute/Documentation - QFor/Repository AS-IS" \
  --store /Users/tom/dev/institute_rag/storage
```

What it does:

- Reads common text formats: .txt, .md, .pdf, .docx, .csv, .rtf
- Presentations: .ppt, .pptx (slide text; image captions when possible)
- Excel: .xlsx, .xls (sheets flattened to CSV‑like text)
- Skips images by default (.png, .jpg, .jpeg, .gif, .bmp, .tiff)
- Shows a progress bar and prints how many documents were loaded
- Persists a vector index under `--store`

PPT/PPTX with WMF:

- If image captioning fails, the CLI will attempt a headless conversion to PDF
  using LibreOffice and then extract text, so slides remain searchable.

Useful flags:

- `--no-progress` to disable the progress bar
- `--no-quiet` to show per‑file fallbacks/warnings
- `--include-ext` and `--exclude-ext` to fine‑tune which files are indexed

## Ask questions

```bash
institute-rag query \
  --question "Vat dit document samen" \
  --store /Users/tom/dev/institute_rag/storage
```

Options:

- `--model` (default `llama3`) – Ollama LLM for responses
- `--embed-model` (default `nomic-embed-text`) – Ollama embeddings
- `--top-k` retrieval depth (default 5)

## Chat over your docs

```bash
institute-rag chat --store /Users/tom/dev/institute_rag/storage
```

## Troubleshooting

- Ollama not running: start with `ollama serve`.
- Model missing: run `ollama pull llama3` and `ollama pull nomic-embed-text`.
- LibreOffice not found (for PPTX→PDF fallback):
  - Install: `brew install --cask libreoffice`
  - Ensure `soffice` is on PATH (the CLI also checks common macOS path).
- Very large folders take time:
  - Narrow the scope with `--include-ext` / `--exclude-ext`
  - Index subfolders separately
  - Keep images excluded for speed

Makefile note for juniors:

- The Makefile is a convenience wrapper for the exact commands above:
  - `make setup` ≈ create venv + `pip install -e .`
  - `make models` ≈ pull `llama3` and `nomic-embed-text`
  - `make serve-ollama` ≈ `ollama serve`
  - `make index/query/chat` ≈ the corresponding CLI calls
If you’re unsure, follow the numbered steps first; later you can use `make`.

## Notes

- Default LLM is `llama3`; override with `--model`.
- Embeddings use `nomic-embed-text`; override with `--embed-model`.
- Re‑run `index` to refresh when documents change.
- Index is persisted in `--store` (LlamaIndex storage context).
