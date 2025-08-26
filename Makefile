# Simple Makefile to bootstrap, index, and interact with the RAG CLI

SHELL := /bin/bash
PYTHON ?= python3
VENV ?= .venv
ACTIVATE = source $(VENV)/bin/activate

# Defaults (override on command line):
SOURCE ?= \
  /Users/tom/Provivo/SynologyDrive/Innocom/Institute/Documentation - QFor/Repository AS-IS
STORE ?= /Users/tom/dev/institute_rag/storage
MODEL ?= llama3
EMBED_MODEL ?= nomic-embed-text

.PHONY: help setup install venv models serve-ollama index query chat clean

help:
	@echo "Targets:"
	@echo "  setup           Create venv and install dependencies"
	@echo "  models          Pull Ollama models ($(MODEL), $(EMBED_MODEL))"
	@echo "  serve-ollama    Start Ollama server (foreground)"
	@echo "  index           Build index (override SOURCE= and STORE=)"
	@echo "  query           Ask a question (QUESTION=...)"
	@echo "  chat            Interactive chat"
	@echo "  clean           Remove venv and build artifacts"

setup: venv install

venv:
	@[ -d $(VENV) ] || $(PYTHON) -m venv $(VENV)

install:
	@$(ACTIVATE) && pip install -e .

models:
	@command -v ollama >/dev/null 2>&1 || { echo "Ollama not found. Install: brew install --cask ollama"; exit 1; }
	@ollama pull $(MODEL)
	@ollama pull $(EMBED_MODEL)

serve-ollama:
	@command -v ollama >/dev/null 2>&1 || { echo "Ollama not found. Install: brew install --cask ollama"; exit 1; }
	@ollama serve

index:
	@$(ACTIVATE) && institute-rag index --source "$(SOURCE)" --store "$(STORE)"

query:
	@if [ -z "$(QUESTION)" ]; then echo "Usage: make query QUESTION=\"...\" [STORE=...]"; exit 2; fi
	@$(ACTIVATE) && institute-rag query --question "$(QUESTION)" --store "$(STORE)"

chat:
	@$(ACTIVATE) && institute-rag chat --store "$(STORE)"

clean:
	@rm -rf $(VENV)
	@find . -name "__pycache__" -type d -prune -exec rm -rf {} +

