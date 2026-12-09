SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

.PHONY: setup lint typ test check attrappe demo

setup:
	uv sync --frozen

lint:
	uv run ruff check .
	uv run ruff format --check .

typ:
	uv run mypy

test:
	uv run coverage run -m pytest -q
	uv run coverage report

check: lint typ test

# Modell-Attrappe als lokaler llama-server-Ersatz (Demo ohne GPU)
attrappe:
	uv run npi attrappe --port 8080

# Phase-1-Ablauf Ende zu Ende ohne Modell; Ergebnisse in demo-lauf/
demo:
	rm -rf demo-lauf
	uv run python -m werkzeuge.demo demo-lauf
