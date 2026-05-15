# Contributing to Axiomatic

## Setup

```bash
git clone git@github.com:atyronesmith/axiomatic.git
cd axiomatic
uv sync --extra dev
pre-commit install
```

## Running Tests

```bash
pytest
```

## Adding a New Task

Each distillation task lives in `axiomatic/tasks/<task_name>/` with:

- `prompt.py` — system prompt and user template for gold label generation
- `scraper.py` — data collection logic for the task's input domain
- `__init__.py` — task metadata (name, description, default base model)

Wire the task into the CLI by adding it to the task registry in `cli.py`.

## Code Style

- Keep it simple — flat files, minimal abstraction
- No comments unless the *why* is non-obvious
- API keys via environment variables only
- Never commit model files (`.bin`, `.safetensors`, `.gguf`)
