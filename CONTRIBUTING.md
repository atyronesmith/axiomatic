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

Each task lives in `axiomatic/tasks/<task_name>/` with:

- `prompt.py` — system prompt and user template for gold label generation
- `scraper.py` — data collection logic for the task's input domain
- `__init__.py` — task metadata (name, description, default backend, default base model if neural)

### Choosing a Backend

| If the task... | Use |
|---|---|
| Extracts fields, matches patterns, maps finite inputs to finite outputs | `rules` |
| Classifies into N categories | `tree` |
| Generates free-form text | `neural` |

When in doubt, start with `rules`. If the LLM can write a function that passes all test cases, you don't need a model.

## Code Style

- Keep it simple — flat files, minimal abstraction
- No comments unless the *why* is non-obvious
- API keys via environment variables only
- Never commit model files (`.bin`, `.safetensors`, `.gguf`)
- Generated code artifacts go in `output/`, not in the source tree
